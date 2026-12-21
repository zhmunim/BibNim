"""One-call analysis following the hybrid method: performance analysis, science mapping
(co-citation AND bibliographic coupling), then the materials for content and integrative analysis."""

from __future__ import annotations

from pathlib import Path

import networkx as nx
import pandas as pd

from . import hybrid, metrics, networks, plots
from .models import Corpus


def analyze(
    corpus: Corpus, out_dir: str | Path = "analysis", top: int = 20,
    min_keyword: int = 3, min_cocitation: int = 3, min_coupling: int = 2,
    resolution: float = 1.0, codebook: list[str] | None = None,
) -> dict:
    out = Path(out_dir)
    (out / "tables").mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(exist_ok=True)
    (out / "networks").mkdir(exist_ok=True)
    T = lambda name: out / "tables" / f"{name}.csv"  # noqa: E731
    F = lambda name: out / "figures" / f"{name}.png"  # noqa: E731
    res: dict = {}

    # 1. Performance analysis -----------------------------------------------------
    tables = {
        "summary": metrics.summary(corpus),
        "annual_production": metrics.annual_production(corpus),
        "top_authors": metrics.top_authors(corpus, top),
        "top_sources": metrics.top_sources(corpus, top),
        "top_countries": metrics.top_countries(corpus, top),
        "top_keywords": metrics.top_keywords(corpus, top * 2),
        "most_cited_documents": metrics.most_cited(corpus, top),
        "most_cited_references": metrics.most_cited_references(corpus, top),
        "lotka": metrics.lotka(corpus),
        "bradford": metrics.bradford(corpus),
        "read_first": metrics.reading_list(corpus, top),
    }
    for k, v in tables.items():
        v.to_csv(T(k), index=False)
    res.update(tables)
    plots.annual_production(tables["annual_production"], F("annual_production"))
    plots.top_bar(tables["top_sources"], "source", "documents", F("top_sources"), "Most productive sources")
    plots.top_bar(tables["top_countries"], "country", "documents", F("top_countries"), "Most productive countries")
    plots.top_bar(tables["top_keywords"], "keyword", "occurrences", F("top_keywords"), "Most frequent author keywords")

    # 2. Science mapping -----------------------------------------------------------
    bc = networks.coupling(corpus, min_shared=min_coupling)
    bc_members = networks.cluster(bc, resolution=resolution)
    cc = networks.cocitation(corpus, min_citations=min_cocitation, top_n=300)
    cc_members = networks.cluster(cc, resolution=resolution)
    kw = networks.cooccurrence(corpus, min_occurrences=min_keyword)
    networks.cluster(kw, resolution=resolution, weight="association")
    co = networks.coauthorship(corpus, unit="country")
    networks.cluster(co, resolution=resolution)
    graphs = {"coupling": bc, "cocitation": cc, "keywords": kw, "countries": co}
    titles = {"coupling": "Bibliographic coupling (research front)", "cocitation": "Co-citation (knowledge base)",
              "keywords": "Keyword co-occurrence (conceptual structure)", "countries": "Country collaboration"}
    for name, G in graphs.items():
        networks.node_table(G).to_csv(T(f"network_{name}"), index=False)
        plots.network(G, F(f"network_{name}"), titles[name],
                      size_attr={"coupling": "citations", "cocitation": "citations"}.get(name, "occurrences"))
        try:  # an export problem must never stop the analysis
            networks.to_gephi(G, out / "networks" / f"{name}.gexf")
            networks.to_vosviewer(G, out / "networks" / f"{name}_vos_map.txt", out / "networks" / f"{name}_vos_network.txt")
        except Exception as e:  # noqa: BLE001
            print(f"Warning: could not export the {name} network for Gephi/VOSviewer ({e}). The analysis continues.")
    res["graphs"] = graphs

    if bc_members and cc_members:
        xt = networks.cluster_crosstab(bc, cc, corpus)
        xt.to_csv(T("fronts_vs_knowledge_bases"))
        res["crosstab"] = xt
    else:
        xt = None
    tm, _ = networks.thematic_map(corpus, min_occurrences=min_keyword, resolution=resolution)
    tm.to_csv(T("thematic_map"), index=False)
    plots.thematic_map(tm, F("thematic_map"))
    res["thematic_map"] = tm

    # 3. Bridge to content analysis ---------------------------------------------
    summ = hybrid.cluster_summary(corpus, bc_members, bc)
    summ.to_csv(T("coupling_clusters"), index=False)
    emerging = hybrid.emerging_keywords(corpus, bc_members)
    emerging.to_csv(T("emerging_keywords"), index=False)
    if bc_members:
        hybrid.export_coding_sheet(corpus, bc_members, out / "coding_sheet.xlsx", codebook=codebook,
                                   G=bc, cocitation_membership=cc_members)
    hybrid.integrative_workbook(out / "integrative_workbook.md", summ, emerging=emerging, crosstab=xt)
    res.update({"clusters": summ, "emerging": emerging, "coupling_membership": bc_members,
                "cocitation_membership": cc_members})

    _index(out, corpus, res)
    return res


def _index(out: Path, corpus: Corpus, res: dict) -> None:
    g: dict[str, nx.Graph] = res["graphs"]
    lines = [
        "# Analysis results", "",
        f"{len(corpus)} documents. Tables are in `tables/`, figures in `figures/`, networks for Gephi/VOSviewer in `networks/`.", "",
        "## 1. Performance analysis", "", res["summary"].to_markdown(index=False), "",
        "### Read these first", "Ranked by local and global citations together. Read them before interpreting the maps.", "",
        res["read_first"][["first_author", "year", "title", "global_citations", "local_citations"]].head(20).to_markdown(index=False), "",
        "## 2. Science mapping", "",
        "| Network | Nodes | Edges | Clusters |", "|---|---|---|---|",
    ]
    for name, G in g.items():
        nclus = len(set(nx.get_node_attributes(G, "cluster").values()))
        lines.append(f"| {name} | {G.number_of_nodes()} | {G.number_of_edges()} | {nclus} |")
    lines += ["", "### Research-front clusters (bibliographic coupling)", "", res["clusters"].to_markdown(index=False), ""]
    if "crosstab" in res:
        lines += ["### Which knowledge bases each research front draws on", "", res["crosstab"].to_markdown(), ""]
    lines += [
        "## 3. Next: content analysis", "",
        "1. Open `coding_sheet.xlsx`: one tab per research-front cluster, most central papers first.",
        "2. Read and code every document (theories, methods, context, findings...). Separate multiple values with `;`.",
        "3. Run `bibnim integrate corpus.jsonl coding_sheet.xlsx` to build the integrative-analysis workbook "
        "with theory prevalence, cross-cluster theories and emerging concepts.", "",
    ]
    (out / "README.md").write_text("\n".join(lines), encoding="utf-8")


def integrate(corpus: Corpus, coded_path: str | Path, out_path: str | Path = "integrative_workbook.md") -> str:
    """Build the integrative-analysis workbook from a coded coding sheet."""
    coded = hybrid.load_coding_sheet(coded_path)
    membership = {str(i): int(c) for i, c in zip(coded["id"], coded["cluster"]) if pd.notna(c)}
    summ = hybrid.cluster_summary(corpus, membership)
    emerging = hybrid.emerging_keywords(corpus, membership)
    out = Path(out_path)
    hybrid.cluster_profiles(coded).to_csv(out.with_name("cluster_profiles.csv"), index=False)
    if "theories" in coded:
        hybrid.theory_landscape(coded).to_csv(out.with_name("theory_landscape.csv"), index=False)
    return hybrid.integrative_workbook(out, summ, coded=coded, emerging=emerging)
