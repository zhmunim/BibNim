"""Performance analysis: descriptive indicators, citations and the classic bibliometric laws."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import date

import pandas as pd

from .models import Corpus, Record, author_key
from .refs import record_keys


def h_index(citations: list[int]) -> int:
    cs = sorted(citations, reverse=True)
    return sum(1 for i, c in enumerate(cs, 1) if c >= i)


def g_index(citations: list[int]) -> int:
    cs, total, g = sorted(citations, reverse=True), 0, 0
    for i, c in enumerate(cs, 1):
        total += c
        if total >= i * i:
            g = i
    return g


def local_citations(corpus: Corpus) -> dict[str, int]:
    """How often each record is cited by other records in the same corpus (matched on DOI / OpenAlex id)."""
    index = {k.lower(): r.id for r in corpus for k in record_keys(r)}
    counts: Counter = Counter()
    for r in corpus:
        cited = {index[ref.lower()] for ref in r.references if ref.lower() in index}
        cited.discard(r.id)
        counts.update(cited)
    return {r.id: counts.get(r.id, 0) for r in corpus}


def summary(corpus: Corpus) -> pd.DataFrame:
    years = [r.year for r in corpus if r.year]
    n = len(corpus)
    authors = Counter(author_key(a) for r in corpus for a in r.authors)
    span = (min(years), max(years)) if years else (None, None)
    by_year = Counter(years)
    cagr = None
    if years and span[1] > span[0] and by_year[span[0]] > 0:
        cagr = ((by_year[span[1]] / by_year[span[0]]) ** (1 / (span[1] - span[0])) - 1) * 100
    this_year = date.today().year
    rows = [
        ("Documents", n),
        ("Timespan", f"{span[0]}–{span[1]}" if years else "n/a"),
        ("Sources (journals, books, etc.)", len({r.source.lower() for r in corpus if r.source})),
        ("Annual growth rate (%)", round(cagr, 2) if cagr is not None else "n/a"),
        ("Average document age (years)", round(sum(this_year - y for y in years) / len(years), 2) if years else "n/a"),
        ("Average citations per document", round(sum(r.cited_by for r in corpus) / n, 2) if n else 0),
        ("References (unique)", len({ref for r in corpus for ref in r.references})),
        ("Author keywords (unique)", len({k.lower() for r in corpus for k in r.keywords})),
        ("Authors", len(authors)),
        ("Single-authored documents", sum(len(r.authors) == 1 for r in corpus)),
        ("Co-authors per document", round(sum(len(r.authors) for r in corpus) / n, 2) if n else 0),
        ("International co-authorship (%)",
         round(100 * sum(len(r.countries) > 1 for r in corpus) / n, 2) if n else 0),
    ]
    return pd.DataFrame(rows, columns=["Indicator", "Value"])


def annual_production(corpus: Corpus) -> pd.DataFrame:
    df = pd.DataFrame([(r.year, r.cited_by) for r in corpus if r.year], columns=["year", "cited_by"])
    if df.empty:
        return pd.DataFrame(columns=["year", "documents", "cumulative", "mean_citations"])
    g = df.groupby("year").agg(documents=("cited_by", "size"), mean_citations=("cited_by", "mean"))
    g = g.reindex(range(int(g.index.min()), int(g.index.max()) + 1), fill_value=0)
    g["cumulative"] = g["documents"].cumsum()
    g["mean_citations"] = g["mean_citations"].round(2)
    return g.reset_index()[["year", "documents", "cumulative", "mean_citations"]]


def top_authors(corpus: Corpus, n: int = 20) -> pd.DataFrame:
    docs: dict[str, list[Record]] = defaultdict(list)
    frac: Counter = Counter()
    for r in corpus:
        keys = list(dict.fromkeys(author_key(a) for a in r.authors if a))
        for k in keys:
            docs[k].append(r)
            frac[k] += 1 / len(keys)
    rows = []
    for k, rs in docs.items():
        cites = [r.cited_by for r in rs]
        years = [r.year for r in rs if r.year]
        rows.append({
            "author": k, "documents": len(rs), "fractional": round(frac[k], 2),
            "citations": sum(cites), "h_index": h_index(cites), "g_index": g_index(cites),
            "first_year": min(years) if years else None,
        })
    df = pd.DataFrame(rows, columns=["author", "documents", "fractional", "citations", "h_index", "g_index", "first_year"])
    return df.sort_values(["documents", "citations"], ascending=False).head(n).reset_index(drop=True)


def top_sources(corpus: Corpus, n: int = 20) -> pd.DataFrame:
    by: dict[str, list[int]] = defaultdict(list)
    names: dict[str, str] = {}
    for r in corpus:
        if r.source:
            key = r.source.lower()
            names.setdefault(key, r.source)
            by[key].append(r.cited_by)
    rows = [{"source": names[k], "documents": len(v), "citations": sum(v), "h_index": h_index(v)} for k, v in by.items()]
    df = pd.DataFrame(rows, columns=["source", "documents", "citations", "h_index"])
    return df.sort_values(["documents", "citations"], ascending=False).head(n).reset_index(drop=True)


def top_countries(corpus: Corpus, n: int = 20) -> pd.DataFrame:
    """Country production. SCP = single-country publications, MCP = multi-country publications."""
    rows: dict[str, Counter] = defaultdict(Counter)
    for r in corpus:
        for c in r.countries:
            rows[c]["documents"] += 1
            rows[c]["citations"] += r.cited_by
            rows[c]["MCP" if len(r.countries) > 1 else "SCP"] += 1
    df = pd.DataFrame([{"country": c, **v} for c, v in rows.items()],
                      columns=["country", "documents", "citations", "SCP", "MCP"]).fillna(0)
    if df.empty:
        return df
    df[["documents", "citations", "SCP", "MCP"]] = df[["documents", "citations", "SCP", "MCP"]].astype(int)
    df["MCP_ratio"] = (df["MCP"] / df["documents"]).round(3)
    return df.sort_values(["documents", "citations"], ascending=False).head(n).reset_index(drop=True)


def top_keywords(corpus: Corpus, n: int = 30, field: str = "keywords") -> pd.DataFrame:
    c = Counter(k.lower().strip() for r in corpus for k in getattr(r, field) if k.strip())
    return pd.DataFrame(c.most_common(n), columns=["keyword", "occurrences"])


def most_cited(corpus: Corpus, n: int = 20) -> pd.DataFrame:
    """Most cited documents by global citations (database) and local citations (within the corpus)."""
    lc = local_citations(corpus)
    this_year = date.today().year
    rows = [{
        "id": r.id, "first_author": author_key(r.authors[0]) if r.authors else "", "year": r.year,
        "title": r.title, "source": r.source, "doi": r.doi,
        "global_citations": r.cited_by, "local_citations": lc[r.id],
        "global_per_year": round(r.cited_by / max(1, this_year - r.year + 1), 2) if r.year else None,
    } for r in corpus]
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values(["global_citations", "local_citations"], ascending=False).head(n).reset_index(drop=True)


def most_cited_references(corpus: Corpus, n: int = 20) -> pd.DataFrame:
    """References cited most often by the corpus (the field's intellectual base)."""
    c = Counter(ref for r in corpus for ref in set(r.references))
    return pd.DataFrame(c.most_common(n), columns=["reference", "citing_documents"])


def lotka(corpus: Corpus) -> pd.DataFrame:
    """Lotka's law: share of authors with k documents, observed vs. inverse-square expectation."""
    counts = Counter(author_key(a) for r in corpus for a in set(r.authors) if a)
    dist = Counter(counts.values())
    total = sum(dist.values())
    if not total:
        return pd.DataFrame(columns=["documents", "authors", "observed", "theoretical"])
    c = 6 / math.pi**2
    rows = [{"documents": k, "authors": v, "observed": round(v / total, 4), "theoretical": round(c / k**2, 4)}
            for k, v in sorted(dist.items())]
    return pd.DataFrame(rows)


def bradford(corpus: Corpus) -> pd.DataFrame:
    """Bradford's law: split sources into three zones holding ~1/3 of the documents each."""
    s = Counter(r.source for r in corpus if r.source).most_common()
    total = sum(v for _, v in s)
    rows, cum = [], 0
    for rank, (src, v) in enumerate(s, 1):
        cum += v
        zone = 1 if cum <= total / 3 or rank == 1 else (2 if cum <= 2 * total / 3 else 3)
        rows.append({"rank": rank, "source": src, "documents": v, "cumulative": cum, "zone": zone})
    return pd.DataFrame(rows, columns=["rank", "source", "documents", "cumulative", "zone"])


def reading_list(corpus: Corpus, n: int = 20, weight_local: float = 0.5) -> pd.DataFrame:
    """'Read first' list: the most impactful documents, ranking local and global citations together.

    Each citation count is turned into a percentile rank, then combined:
    score = weight_local * local_rank + (1 - weight_local) * global_rank.
    Local citations show importance *to this field*; global ones show general impact.
    """
    df = most_cited(corpus, n=len(corpus))
    if df.empty:
        return df
    df["score"] = (weight_local * df["local_citations"].rank(pct=True)
                   + (1 - weight_local) * df["global_citations"].rank(pct=True)).round(4)
    return df.sort_values(["score", "global_citations"], ascending=False).head(n).reset_index(drop=True)
