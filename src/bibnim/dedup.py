"""Duplicate detection and merging across databases.

Matching, in order of confidence:
  1. same DOI                                                   -> merged
  2. same title (fuzzy >= title_threshold), year within window,
     and compatible first author                                -> merged
  3. similar title (review_threshold <= score < title_threshold),
     or same title but a different first author                 -> written to a review file
Pairs with two *different* DOIs are never merged (e.g. an article and its erratum).

Merging follows a field-level policy (which database to trust for each field) and records
where every value came from in `Record.provenance`.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, fields
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

from .models import DICT_FIELDS, LIST_FIELDS, Corpus, Record, author_key, normalize_title
from .refs import unify_reference_keys

# Which database wins for each field (first non-empty value in this order).
# "union" merges list fields; "max" takes the highest number.
DEFAULT_POLICY: dict[str, list[str] | str] = {
    "title": ["wos", "scopus", "openalex", "bibtex", "ris"],
    "authors": ["scopus", "wos", "openalex", "bibtex", "ris"],
    "abstract": ["scopus", "wos", "openalex", "bibtex", "ris"],
    "source": ["wos", "scopus", "openalex", "bibtex", "ris"],
    "affiliations": ["scopus", "wos", "openalex", "bibtex", "ris"],
    "countries": "union",
    "keywords": "union",
    "index_keywords": "union",
    "references": "union",
    "cited_by": "max",
}
_DEFAULT_ORDER = ["scopus", "wos", "openalex", "bibtex", "ris"]


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        self.p[self.find(a)] = self.find(b)


def _surname(r: Record) -> str:
    return author_key(r.authors[0]).rsplit(" ", 1)[0].lower() if r.authors else ""


def _authors_compatible(a: Record, b: Record) -> bool:
    sa, sb = _surname(a), _surname(b)
    if not sa or not sb:
        return True
    return sa == sb or fuzz.ratio(sa, sb) >= 85 or sa in sb or sb in sa


def find_duplicates(
    corpus: Corpus, title_threshold: float = 95.0, review_threshold: float = 85.0, year_window: int = 1,
) -> tuple[list[list[int]], pd.DataFrame]:
    """Return (groups of record indices that are the same work, pairs that need a human decision)."""
    recs = corpus.records
    uf = _UnionFind(len(recs))
    reasons: dict[tuple[int, int], str] = {}

    by_doi: dict[str, int] = {}
    for i, r in enumerate(recs):
        if r.doi:
            if r.doi in by_doi:
                uf.union(i, by_doi[r.doi])
            else:
                by_doi[r.doi] = i

    titles = [normalize_title(r.title) for r in recs]
    by_year: dict[int | None, list[int]] = defaultdict(list)
    for i, r in enumerate(recs):
        if len(titles[i]) >= 10:
            by_year[r.year].append(i)

    review = []
    years = sorted(y for y in by_year if y is not None)
    blocks = []  # (indices a, indices b, same_block)
    for y in years:
        blocks.append((by_year[y], by_year[y], True))
        for dy in range(1, year_window + 1):
            if y + dy in by_year:
                blocks.append((by_year[y], by_year[y + dy], False))
        if None in by_year:
            blocks.append((by_year[y], by_year[None], False))
    if None in by_year:
        blocks.append((by_year[None], by_year[None], True))

    for A, B, same in blocks:
        for ia, a in enumerate(A):
            for b in (B[ia + 1 :] if same else B):
                if uf.find(a) == uf.find(b):
                    continue
                ra, rb = recs[a], recs[b]
                if ra.doi and rb.doi and ra.doi != rb.doi:
                    continue
                ta, tb = titles[a], titles[b]
                if abs(len(ta) - len(tb)) > 0.35 * max(len(ta), len(tb)):
                    continue
                score = fuzz.ratio(ta, tb)
                if score < review_threshold:
                    continue
                compatible = _authors_compatible(ra, rb)
                if score >= title_threshold and compatible:
                    uf.union(a, b)
                    reasons[(a, b)] = f"title {score:.0f}"
                else:
                    review.append({
                        "id_a": ra.id, "id_b": rb.id, "title_score": round(score, 1),
                        "same_first_author": compatible, "year_a": ra.year, "year_b": rb.year,
                        "origin_a": ra.origin, "origin_b": rb.origin,
                        "title_a": ra.title, "title_b": rb.title,
                        "first_author_a": ra.authors[0] if ra.authors else "",
                        "first_author_b": rb.authors[0] if rb.authors else "",
                        "doi_a": ra.doi, "doi_b": rb.doi, "source_a": ra.source, "source_b": rb.source,
                        "decision": "",
                    })

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(recs)):
        groups[uf.find(i)].append(i)
    review_df = pd.DataFrame(review, columns=[
        "id_a", "id_b", "title_score", "same_first_author", "year_a", "year_b", "origin_a", "origin_b",
        "title_a", "title_b", "first_author_a", "first_author_b", "doi_a", "doi_b", "source_a", "source_b",
        "decision"])
    return [sorted(g) for g in groups.values()], review_df.sort_values("title_score", ascending=False, ignore_index=True)


def merge_records(group: list[Record], policy: dict | None = None) -> Record:
    """Merge records describing the same work, field by field, recording provenance."""
    policy = {**DEFAULT_POLICY, **(policy or {})}
    by_db = {}
    for r in group:
        for db in r.origin.split("+"):
            by_db.setdefault(db, r)
    out = Record()
    prov: dict[str, str] = {}
    for f in fields(Record):
        name = f.name
        if name in ("id", "origin", "origin_id") or name in DICT_FIELDS:
            continue
        rule = policy.get(name, _DEFAULT_ORDER)
        if rule == "union":
            merged, seen = [], set()
            for r in group:
                for x in getattr(r, name):
                    k = x.lower() if isinstance(x, str) else x
                    if k not in seen:
                        seen.add(k)
                        merged.append(x)
            setattr(out, name, merged)
            prov[name] = "+".join(sorted({db for r in group if getattr(r, name) for db in r.origin.split("+")}))
        elif rule == "max":
            best = max(group, key=lambda r: getattr(r, name) or 0)
            setattr(out, name, getattr(best, name))
            prov[name] = best.origin
        else:
            order = list(rule) + [d for d in by_db if d not in rule]
            candidates = [by_db[d] for d in order if d in by_db] + list(group)
            for r in candidates:
                v = getattr(r, name)
                if v not in ("", None, [], 0):
                    setattr(out, name, list(v) if isinstance(v, list) else v)
                    prov[name] = r.origin
                    break
    out.origin = "+".join(sorted({db for r in group for db in r.origin.split("+") if db}))
    out.origin_id = group[0].origin_id
    for r in group:
        out.source_ids.update(r.source_ids)
        out.citations_by_source.update(r.citations_by_source)
        out.ref_aliases.update(r.ref_aliases)
        for k, v in r.provenance.items():
            prov.setdefault(k, v)
    out.provenance = {k: v for k, v in prov.items() if v}
    out.id = group[0].id
    return out


def deduplicate(
    corpus: Corpus, title_threshold: float = 95.0, review_threshold: float = 85.0,
    year_window: int = 1, policy: dict | None = None, review_path: str | Path | None = None,
) -> tuple[Corpus, pd.DataFrame]:
    """Merge duplicates. Returns (clean corpus, log of merged records).

    Uncertain pairs are written to `review_path` (CSV) if given: mark 'decision' as
    same / different, then call apply_review_decisions()."""
    groups, review = find_duplicates(corpus, title_threshold, review_threshold, year_window)
    out, log = [], []
    for g in sorted(groups, key=min):
        members = [Record(**_copy(corpus.records[i])) for i in g]
        merged = merge_records(members, policy) if len(members) > 1 else members[0]
        if len(members) > 1:
            dois = {m.doi for m in members}
            match = "doi" if len(dois) == 1 and "" not in dois else ("title" if dois == {""} else "doi + title")
            for m in members:
                if m.id != merged.id:
                    log.append({"removed_id": m.id, "kept_id": merged.id, "match": match, "title": m.title,
                                "doi": m.doi, "origin": m.origin, "merged_origins": merged.origin})
        out.append(merged)
    clean = Corpus()
    clean.records = out
    unify_reference_keys(clean)
    # point review pairs at the records that survived the merge
    kept = {corpus.records[i].id: corpus.records[min(g)].id for g in groups for i in g}
    if len(review):
        review["id_a"] = review["id_a"].map(kept)
        review["id_b"] = review["id_b"].map(kept)
        review = review[review["id_a"] != review["id_b"]]
        pair = review[["id_a", "id_b"]].apply(lambda x: tuple(sorted(x)), axis=1)
        review = review.loc[~pair.duplicated()].reset_index(drop=True)
    if review_path:
        review.to_csv(review_path, index=False)
    return clean, pd.DataFrame(log, columns=["removed_id", "kept_id", "match", "title", "doi", "origin", "merged_origins"])


def _copy(r: Record) -> dict:
    return asdict(r)


def apply_review_decisions(corpus: Corpus, review_csv: str | Path, policy: dict | None = None) -> tuple[Corpus, int]:
    """Merge the pairs a reviewer marked as the same work (decision: same / yes / duplicate)."""
    df = pd.read_csv(review_csv, dtype=str, keep_default_na=False)
    same = df[df["decision"].str.strip().str.lower().isin(["same", "yes", "y", "duplicate", "dup", "1"])]
    idx = {r.id: i for i, r in enumerate(corpus.records)}
    uf = _UnionFind(len(corpus))
    for a, b in zip(same["id_a"], same["id_b"]):
        if a in idx and b in idx:
            uf.union(idx[a], idx[b])
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(corpus)):
        groups[uf.find(i)].append(i)
    out = Corpus()
    out.records = [merge_records([corpus.records[i] for i in g], policy) if len(g) > 1 else corpus.records[g[0]]
                   for g in sorted(groups.values(), key=min)]
    unify_reference_keys(out)
    return out, len(corpus) - len(out)


__all__ = ["DEFAULT_POLICY", "find_duplicates", "merge_records", "deduplicate", "apply_review_decisions", "LIST_FIELDS"]
