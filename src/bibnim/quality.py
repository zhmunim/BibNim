"""Data-quality diagnostics for single and merged corpora (for the methods section)."""

from __future__ import annotations

from collections import Counter

import pandas as pd

from .models import Corpus

CHECK_FIELDS = ["title", "authors", "year", "source", "doi", "abstract", "keywords", "index_keywords",
                "affiliations", "countries", "references", "cited_by", "doc_type", "language"]


def _filled(v) -> bool:
    return v not in ("", None, [], {}, 0)


def completeness(corpus: Corpus, by: str = "origin") -> pd.DataFrame:
    """Share (%) of records with each field filled, per database (or for the whole corpus if by=None)."""
    groups: dict[str, list] = {}
    for r in corpus:
        groups.setdefault(getattr(r, by) if by else "all", []).append(r)
    out = {}
    for g, recs in sorted(groups.items()):
        out[f"{g} (n={len(recs)})"] = {f: round(100 * sum(_filled(getattr(r, f)) for r in recs) / len(recs), 1)
                                        for f in CHECK_FIELDS}
    df = pd.DataFrame(out)
    df.index.name = "field"
    return df


def overlap(corpus: Corpus) -> pd.DataFrame:
    """How many merged records were found in each combination of databases."""
    c = Counter(r.origin for r in corpus)
    total = sum(c.values())
    df = pd.DataFrame([{"databases": k.replace("+", " + "), "records": v, "share_%": round(100 * v / total, 1)}
                       for k, v in c.most_common()])
    return df


def coverage(corpus: Corpus) -> pd.DataFrame:
    """Records each database contributed, and how many only that database had."""
    dbs = sorted({d for r in corpus for d in r.origin.split("+") if d})
    rows = []
    for d in dbs:
        has = [r for r in corpus if d in r.origin.split("+")]
        rows.append({"database": d, "records": len(has),
                     "unique_to_database": sum(r.origin == d for r in has),
                     "share_of_corpus_%": round(100 * len(has) / len(corpus), 1)})
    return pd.DataFrame(rows)


def citation_agreement(corpus: Corpus) -> pd.DataFrame:
    """Compare citation counts between databases for records found in more than one."""
    dbs = sorted({d for r in corpus for d in r.citations_by_source})
    rows = []
    for i, a in enumerate(dbs):
        for b in dbs[i + 1:]:
            pairs = [(r.citations_by_source[a], r.citations_by_source[b]) for r in corpus
                     if a in r.citations_by_source and b in r.citations_by_source]
            if len(pairs) < 2:
                continue
            s = pd.DataFrame(pairs, columns=[a, b])
            rows.append({"database_a": a, "database_b": b, "records_in_both": len(s),
                         "median_a": s[a].median(), "median_b": s[b].median(),
                         "spearman_rho": round(s[a].rank().corr(s[b].rank()), 3)})
    return pd.DataFrame(rows)


def reference_resolution(corpus: Corpus) -> pd.DataFrame:
    """How many cited references carry a DOI vs a parsed key vs an unparsed raw string.
    Unparsed strings cannot be matched across databases."""
    c = Counter()
    for r in corpus:
        for ref in r.references:
            if ref.startswith("10."):
                c["DOI"] += 1
            elif ref.startswith("W") and ref[1:].isdigit():
                c["OpenAlex id (resolve to DOI to match other databases)"] += 1
            elif ", V" in ref and ", P" in ref:
                c["author-year-volume-page key"] += 1
            else:
                c["unparsed text"] += 1
    total = sum(c.values()) or 1
    return pd.DataFrame([{"reference_type": k, "references": v, "share_%": round(100 * v / total, 1)}
                         for k, v in c.most_common()])


def problems(corpus: Corpus) -> pd.DataFrame:
    """Records worth a manual look: missing year/authors/title, suspicious years, errata/retractions."""
    rows = []
    for r in corpus:
        issues = []
        if not r.title:
            issues.append("no title")
        if not r.authors:
            issues.append("no authors")
        if not r.year:
            issues.append("no year")
        elif r.year < 1900 or r.year > pd.Timestamp.today().year + 1:
            issues.append("implausible year")
        if r.doc_type in ("erratum", "retraction"):
            issues.append(r.doc_type)
        if r.title and r.title.isupper():
            issues.append("title in capitals")
        if issues:
            rows.append({"id": r.id, "origin": r.origin, "title": r.title[:120], "issues": "; ".join(issues)})
    return pd.DataFrame(rows, columns=["id", "origin", "title", "issues"])


def quality_report(
    merged: Corpus, raw: Corpus | None = None, duplicate_log: pd.DataFrame | None = None,
    review: pd.DataFrame | None = None, audit: pd.DataFrame | None = None,
) -> str:
    """Markdown report of the whole preparation stage."""
    md = ["# Data preparation report", ""]
    if raw is not None:
        md += ["## Records imported", "",
               pd.Series(Counter(r.origin for r in raw), name="records").rename_axis("database").reset_index().to_markdown(index=False), "",
               "## Field completeness before merging (% of records)", "", completeness(raw).to_markdown(), ""]
    md += [f"## Merged corpus: {len(merged)} unique records", ""]
    if duplicate_log is not None:
        groups = duplicate_log.drop_duplicates("kept_id")["match"].value_counts()
        md += [f"Duplicate records removed: **{len(duplicate_log)}**, in {groups.sum()} merged groups "
               f"({groups.get('doi', 0)} matched on DOI, {groups.get('doi + title', 0)} on DOI plus title for records "
               f"missing a DOI, {groups.get('title', 0)} on title + first author + year only).", ""]
    if review is not None:
        md += [f"Uncertain pairs sent for manual review: **{len(review)}**.", ""]
    md += ["### Database overlap", "", overlap(merged).to_markdown(index=False), "",
           "### Contribution of each database", "", coverage(merged).to_markdown(index=False), "",
           "### Field completeness after merging (%)", "", completeness(merged, by=None).to_markdown(), ""]
    ca = citation_agreement(merged)
    if not ca.empty:
        md += ["### Citation counts across databases", "", ca.to_markdown(index=False), ""]
    md += ["### Cited references", "", reference_resolution(merged).to_markdown(index=False), ""]
    if audit is not None and len(audit):
        summary = audit.groupby(["step", "field"])["records"].sum().reset_index()
        md += ["## Cleaning steps", "", summary.to_markdown(index=False), "",
               "The full list of changes is in `cleaning_audit.csv`.", ""]
    pr = problems(merged)
    md += [f"## Records flagged for checking: {len(pr)}", ""]
    if len(pr):
        md += [pr.head(30).to_markdown(index=False), ""]
    return "\n".join(md)
