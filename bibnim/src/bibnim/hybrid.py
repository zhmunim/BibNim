"""The hybrid review method: from science mapping to content analysis to integrative analysis.

Bibliometric reviews are often criticised for describing a field without advancing theory.
This module turns the science-mapping output into structured reading and coding work, then
assembles the coded evidence for the integrative (theory-building) analysis:

    1. performance analysis   -> metrics.reading_list()      "what to read first"
    2. science mapping        -> networks.coupling()/cocitation() + cluster()
    3. content analysis       -> export_coding_sheet() -> researchers code each cluster
                                 -> load_coding_sheet() -> cluster_profiles(), theory_landscape()
    4. integrative analysis   -> integrative_workbook(): per-cluster evidence + guiding questions

The integrative analysis itself is the researcher's work; the package organizes the evidence.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx
import pandas as pd

from .metrics import local_citations
from .models import Corpus, author_key

# Coding columns for directed content analysis. Adapt freely to your field.
DEFAULT_CODEBOOK = [
    "research_stream", "theories", "concepts_constructs", "method", "data_source", "sample_size",
    "country_of_focus", "industry_of_focus", "independent_variables", "dependent_variables",
    "moderators", "mediators", "controls", "significant_hypotheses", "main_findings",
    "novel_contribution", "future_research", "remarks",
]
MULTI_VALUE_SEP = ";"

# Guiding questions for the integrative analysis, grouped by the step they belong to.
INTEGRATIVE_QUESTIONS = {
    "From the content analysis": [
        "Which theories come out of the coded documents, and which concepts or constructs do they rest on?",
        "How common is each theory in each cluster, and does that match the cluster's structure?",
        "Does the use of a theory change as the cluster develops over time?",
        "Which new concepts or constructs appear, and does any existing theory account for them?",
    ],
    "Integrative analysis": [
        "Do theories in the corpus contradict each other, even if no paper says so openly?",
        "Are there emerging or minority theories that could explain the findings better?",
        "Do the constructs and theories have counterparts in other disciplines that could be borrowed?",
    ],
}


def _split(v) -> list[str]:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return []
    return [x.strip() for x in str(v).split(MULTI_VALUE_SEP) if x.strip()]


# --- cluster descriptions ---------------------------------------------------------
def cluster_summary(corpus: Corpus, membership: dict[str, int], G: nx.Graph | None = None,
                    top_keywords: int = 8, top_docs: int = 5) -> pd.DataFrame:
    """Describe each cluster of documents: size, years, keywords, central and most cited papers."""
    by_id = {r.id: r for r in corpus}
    pr = nx.pagerank(G, weight="weight") if G is not None and G.number_of_nodes() else {}
    groups: dict[int, list] = defaultdict(list)
    for doc_id, c in membership.items():
        if doc_id in by_id:
            groups[c].append(by_id[doc_id])
    rows = []
    for c, recs in sorted(groups.items()):
        years = [r.year for r in recs if r.year]
        kw = Counter(k.lower() for r in recs for k in (r.keywords or r.index_keywords))
        central = sorted(recs, key=lambda r: pr.get(r.id, 0), reverse=True)[:top_docs]
        cited = sorted(recs, key=lambda r: r.cited_by, reverse=True)[:top_docs]
        fmt = lambda r: f"{author_key(r.authors[0]) if r.authors else 'Anon'} ({r.year})"  # noqa: E731
        rows.append({
            "cluster": c, "documents": len(recs),
            "years": f"{min(years)}–{max(years)}" if years else "",
            "median_year": int(pd.Series(years).median()) if years else None,
            "top_keywords": "; ".join(k for k, _ in kw.most_common(top_keywords)),
            "most_central": "; ".join(map(fmt, central)) if pr else "",
            "most_cited": "; ".join(map(fmt, cited)),
        })
    return pd.DataFrame(rows)


def emerging_keywords(corpus: Corpus, membership: dict[str, int], recent_years: int = 4,
                      min_occurrences: int = 2) -> pd.DataFrame:
    """Keywords that appear in a cluster only in its most recent years: possible new directions
    that the established cluster label does not yet cover."""
    by_id = {r.id: r for r in corpus}
    rows = []
    for c in sorted(set(membership.values())):
        recs = [by_id[i] for i, k in membership.items() if k == c and i in by_id and by_id[i].year]
        if not recs:
            continue
        last = max(r.year for r in recs)
        first_seen: dict[str, int] = {}
        count: Counter = Counter()
        for r in recs:
            for k in {k.lower() for k in r.keywords}:
                first_seen[k] = min(first_seen.get(k, r.year), r.year)
                count[k] += 1
        for k, y in first_seen.items():
            if y > last - recent_years and count[k] >= min_occurrences:
                rows.append({"cluster": c, "keyword": k, "first_year": y, "occurrences": count[k]})
    df = pd.DataFrame(rows, columns=["cluster", "keyword", "first_year", "occurrences"])
    return df.sort_values(["cluster", "occurrences"], ascending=[True, False]).reset_index(drop=True)


# --- content analysis --------------------------------------------------------------
def export_coding_sheet(
    corpus: Corpus, membership: dict[str, int], path: str | Path,
    codebook: list[str] | None = None, G: nx.Graph | None = None,
    cocitation_membership: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Write a coding sheet for directed content analysis, one block (or Excel tab) per cluster.

    Rows are ordered by centrality within each cluster, so the documents that define a
    cluster are read first. Metadata is pre-filled; the codebook columns are left for coders.
    """
    codebook = codebook or DEFAULT_CODEBOOK
    by_id = {r.id: r for r in corpus}
    lc = local_citations(corpus)
    pr = nx.pagerank(G, weight="weight") if G is not None and G.number_of_nodes() else {}
    rows = []
    for doc_id, c in membership.items():
        r = by_id.get(doc_id)
        if r is None:
            continue
        row = {
            "id": r.id, "cluster": c, "centrality": round(pr.get(r.id, 0), 5),
            "authors": "; ".join(r.authors), "year": r.year, "title": r.title, "source": r.source,
            "keywords": "; ".join(r.keywords), "doi": r.doi,
            "url": f"https://doi.org/{r.doi}" if r.doi else "",
            "global_citations": r.cited_by, "local_citations": lc.get(r.id, 0), "abstract": r.abstract,
        }
        if cocitation_membership:
            roots = Counter(cocitation_membership[ref] for ref in r.references if ref in cocitation_membership)
            row["main_knowledge_base"] = roots.most_common(1)[0][0] if roots else ""
        row.update({col: "" for col in codebook})
        rows.append(row)
    df = pd.DataFrame(rows).sort_values(["cluster", "centrality", "global_citations"], ascending=[True, False, False])
    path = Path(path)
    if path.suffix == ".xlsx":
        with pd.ExcelWriter(path) as xw:
            for c, part in df.groupby("cluster"):
                part.to_excel(xw, sheet_name=f"Cluster {c}", index=False)
            pd.DataFrame({"column": codebook, "instructions": ""}).to_excel(xw, sheet_name="Codebook", index=False)
    else:
        df.to_csv(path, index=False)
    return df.reset_index(drop=True)


def load_coding_sheet(path: str | Path) -> pd.DataFrame:
    """Read a coded sheet back (CSV, or XLSX with one tab per cluster)."""
    path = Path(path)
    if path.suffix == ".xlsx":
        sheets = pd.read_excel(path, sheet_name=None, dtype=str)
        df = pd.concat([s for name, s in sheets.items() if name.startswith("Cluster")], ignore_index=True)
    else:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df["cluster"] = pd.to_numeric(df["cluster"], errors="coerce").astype("Int64")
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    return df.fillna("")


def cluster_profiles(coded: pd.DataFrame,
                     fields: tuple[str, ...] = ("theories", "method", "country_of_focus", "industry_of_focus"),
                     top: int = 10) -> pd.DataFrame:
    """Prevalence of each coded value per cluster (share of the cluster's coded documents)."""
    rows = []
    for c, part in coded.groupby("cluster"):
        coded_docs = part[[f for f in fields if f in part]].apply(lambda s: s.str.strip().ne("")).any(axis=1).sum()
        for f in fields:
            if f not in part:
                continue
            counts = Counter(v for cell in part[f] for v in _split(cell))
            for v, n in counts.most_common(top):
                rows.append({"cluster": c, "field": f, "value": v, "documents": n,
                             "share": round(n / coded_docs, 3) if coded_docs else None})
    return pd.DataFrame(rows, columns=["cluster", "field", "value", "documents", "share"])


def theory_landscape(coded: pd.DataFrame, field: str = "theories", recent_years: int = 3,
                     minority_max: int = 2) -> pd.DataFrame:
    """Where each theory lives and how it moves, with flags that feed the integrative questions:

    cross_cluster  used in 2+ clusters: a bridge between streams, or a sign of competing uses
    recent         first used in the last `recent_years`: an incipient theory
    minority       used by <= `minority_max` documents: a non-mainstream alternative
    """
    rows = []
    max_year = pd.to_numeric(coded["year"], errors="coerce").max()
    occ: dict[str, list] = defaultdict(list)
    for _, r in coded.iterrows():
        for t in _split(r.get(field, "")):
            occ[t].append((r["cluster"], r["year"]))
    for t, uses in occ.items():
        clusters = sorted({int(c) for c, _ in uses if pd.notna(c)})
        years = [int(y) for _, y in uses if pd.notna(y) and y != ""]
        rows.append({
            "theory": t, "documents": len(uses), "clusters": ", ".join(map(str, clusters)),
            "n_clusters": len(clusters), "first_year": min(years) if years else None,
            "last_year": max(years) if years else None,
            "cross_cluster": len(clusters) > 1,
            "recent": bool(years) and pd.notna(max_year) and min(years) > max_year - recent_years,
            "minority": len(uses) <= minority_max,
        })
    df = pd.DataFrame(rows, columns=["theory", "documents", "clusters", "n_clusters", "first_year",
                                     "last_year", "cross_cluster", "recent", "minority"])
    return df.sort_values("documents", ascending=False).reset_index(drop=True)


# --- integrative analysis ----------------------------------------------------------
def integrative_workbook(
    path: str | Path,
    summary: pd.DataFrame,
    coded: pd.DataFrame | None = None,
    emerging: pd.DataFrame | None = None,
    crosstab: pd.DataFrame | None = None,
    title: str = "Integrative analysis workbook",
) -> str:
    """Write a Markdown workbook: for each cluster, the quantitative and coded evidence next to
    the guiding questions, with space for the researcher's interpretation."""
    profiles = cluster_profiles(coded) if coded is not None and len(coded) else pd.DataFrame()
    landscape = theory_landscape(coded) if coded is not None and "theories" in coded else pd.DataFrame()
    out = [f"# {title}", "",
           "Each section collects the evidence for one cluster. The answers are yours to write: "
           "this is where the review moves from describing the field to theorizing about it.", ""]

    if not landscape.empty:
        out += ["## Theories across the whole corpus", "",
                landscape.to_markdown(index=False), "",
                "*cross_cluster*: possible bridge or conflict; *recent*: incipient theory; "
                "*minority*: non-mainstream alternative.", ""]
    if crosstab is not None and not crosstab.empty:
        out += ["## Research fronts vs. knowledge bases", "",
                "Rows are bibliographic-coupling clusters (current streams); columns are co-citation "
                "clusters (intellectual roots). Cells count shared references.", "",
                crosstab.to_markdown(), ""]

    for _, s in summary.iterrows():
        c = s["cluster"]
        out += [f"## Cluster {c}", "",
                f"- **Documents:** {s['documents']} ({s['years']})",
                f"- **Top keywords:** {s['top_keywords']}",
                f"- **Most central:** {s.get('most_central', '')}",
                f"- **Most cited:** {s['most_cited']}", "",
                "**Proposed label:** _______________________", ""]
        if emerging is not None and not emerging.empty:
            e = emerging[emerging["cluster"] == c]
            if len(e):
                out += ["**Emerging keywords:** " + ", ".join(f"{k} ({y})" for k, y in zip(e["keyword"], e["first_year"])), ""]
        if not profiles.empty:
            p = profiles[profiles["cluster"] == c]
            for f, part in p.groupby("field"):
                out.append(f"**{f.replace('_', ' ').capitalize()}:** " +
                           ", ".join(f"{v} ({n})" for v, n in zip(part["value"], part["documents"])))
            out.append("")
        for group, qs in INTEGRATIVE_QUESTIONS.items():
            out += [f"### {group}", ""]
            for q in qs:
                out += [f"- {q}", "  > ", ""]
    text = "\n".join(out)
    Path(path).write_text(text, encoding="utf-8")
    return text
