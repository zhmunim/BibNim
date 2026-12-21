"""One-call analysis following the hybrid method: performance analysis, science mapping
(co-citation AND bibliographic coupling), then the materials for content and integrative analysis."""

from __future__ import annotations

from pathlib import Path

import networkx as nx
import pandas as pd

import math
from collections import Counter, defaultdict

from . import atlas, figures, hybrid, metrics, networks, plots, temporal
from .explorer import KINDS, build_explorer, ref_label, reference_labels
from .models import Corpus


def analyze(
    corpus: Corpus, out_dir: str | Path = "analysis", top: int = 20,
    min_keyword: int = 3, min_cocitation: int = 3, min_coupling: int = 2,
    resolution: float = 1.0, codebook: list[str] | None = None, title: str = "Research landscape",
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
    _annotate(corpus, graphs)
    names = {k: cluster_names(G, corpus, k) for k, G in graphs.items()}
    titles = {"coupling": "Research fronts: bibliographic coupling of documents",
              "cocitation": "Knowledge base: co-citation of cited works",
              "keywords": "Conceptual structure: keyword co-occurrence", "countries": "Country collaboration"}
    subtitles = {"coupling": "Documents linked when they cite the same works. Size = global citations.",
                 "cocitation": "Cited works linked when cited together. Size = times cited in the corpus.",
                 "keywords": "Author keywords linked when they appear together. Size = occurrences.",
                 "countries": "Countries linked by co-authored documents. Size = documents."}
    sizes = {"coupling": "citations", "cocitation": "citations", "keywords": "occurrences", "countries": "occurrences"}
    bridges = {}
    for name, G in graphs.items():
        networks.node_table(G).to_csv(T(f"network_{name}"), index=False)
        bridges[name] = figures.bridges_table(G)
        bridges[name].to_csv(T(f"bridges_{name}"), index=False)
        pd.DataFrame([{"cluster": c, "label": lab, "size": sum(1 for _, d in G.nodes(data=True) if d.get("cluster") == c)}
                      for c, lab in sorted(names[name].items())]).to_csv(T(f"clusters_{name}"), index=False)
        figures.network_map(G, F(f"network_{name}"), titles[name], size_attr=sizes[name], cluster_names=names[name],
                            subtitle=subtitles[name])
        try:  # an export problem must never stop the analysis
            networks.to_gephi(G, out / "networks" / f"{name}.gexf")
            networks.to_vosviewer(G, out / "networks" / f"{name}_vos_map.txt", out / "networks" / f"{name}_vos_network.txt")
        except Exception as e:  # noqa: BLE001
            print(f"Warning: could not export the {name} network for Gephi/VOSviewer ({e}). The analysis continues.")
    figures.network_map(kw, F("network_keywords_by_year"), "Conceptual structure over time: keywords by mean publication year",
                        size_attr="occurrences", color_by="year",
                        subtitle="Darker = used in more recent documents (an overlay map). Size = occurrences.")
    res["graphs"], res["cluster_names"], res["bridges"] = graphs, names, bridges

    # Interactive explorers: users choose the thresholds; clusters and layout update live
    (out / "interactive").mkdir(exist_ok=True)
    for kind in KINDS:
        try:
            build_explorer(corpus, kind, out / "interactive" / f"{kind}.html")
        except Exception as e:  # noqa: BLE001
            print(f"Warning: could not build the interactive {kind} map ({e}).")

    if bc_members and cc_members:
        xt = networks.cluster_crosstab(bc, cc, corpus)
        xt.to_csv(T("fronts_vs_knowledge_bases"))
        res["crosstab"] = xt
        figures.fronts_to_bases(xt, F("fronts_to_knowledge_bases"), names["coupling"], names["cocitation"])
        figures.fronts_to_bases_interactive(xt, out / "interactive" / "fronts_to_knowledge_bases.html",
                                            names["coupling"], names["cocitation"])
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

    # CiteSpace-style temporal analysis: bursts of keywords and cited works
    labels = reference_labels(corpus)
    res["bursts_keywords"] = temporal.bursts(corpus, "keywords")
    res["bursts_references"] = temporal.bursts(corpus, "references", labels=labels)
    res["bursts_keywords"].to_csv(T("bursts_keywords"), index=False)
    res["bursts_references"].to_csv(T("bursts_references"), index=False)
    last_year = max((r.year for r in corpus if r.year), default=None)
    figures.bursts_chart(res["bursts_keywords"], F("bursts_keywords"), "Keyword bursts", last_year=last_year)
    figures.bursts_chart(res["bursts_references"], F("bursts_references"), "Citation bursts of cited works", last_year=last_year)
    quality = []
    for name in ("coupling", "cocitation", "keywords"):
        per, mean = temporal.silhouette(graphs[name])
        quality.append({"network": name, "modularity": temporal.modularity(graphs[name]), "mean_silhouette": mean,
                        **{f"silhouette_cluster_{c}": v for c, v in sorted(per.items())[:12]}})
    res["quality"] = pd.DataFrame(quality)
    res["quality"].to_csv(T("cluster_quality"), index=False)

    # The Atlas: one interactive report with every view and sentences written from the data
    try:
        atlas.build_atlas(corpus, res, out / "atlas.html", title=title)
        figures.strata_chart(corpus, cc, F("knowledge_base_timeline"), labels=labels, ref_bursts=res["bursts_references"])
    except Exception as e:  # noqa: BLE001
        print(f"Warning: could not build the atlas ({e}).")

    _index(out, corpus, res)
    return res


def _annotate(corpus: Corpus, graphs: dict) -> None:
    """Give every node a readable label and a mean year (used for overlay maps)."""
    labels = reference_labels(corpus)
    cc = graphs["cocitation"]
    years_ref: dict = defaultdict(list)
    for r in corpus:
        for k in set(r.references):
            if k in cc and r.year:
                years_ref[k].append(r.year)
    for n in cc:
        cc.nodes[n]["label"] = ref_label(n, labels)
        ys = years_ref.get(n)
        cc.nodes[n]["year"] = round(sum(ys) / len(ys), 1) if ys else None
    kw = graphs["keywords"]
    years_kw: dict = defaultdict(list)
    for r in corpus:
        for k in {k.lower().strip() for k in r.keywords}:
            if k in kw and r.year:
                years_kw[k].append(r.year)
    for n in kw:
        kw.nodes[n]["label"] = n
        ys = years_kw.get(n)
        kw.nodes[n]["year"] = round(sum(ys) / len(ys), 1) if ys else None
    for n in graphs["countries"]:
        graphs["countries"].nodes[n]["label"] = n


def cluster_names(G: nx.Graph, corpus: Corpus, kind: str, n_terms: int = 3) -> dict[int, str]:
    """Short names for clusters. Coupling clusters are named by their most distinctive keywords
    (tf-idf against the whole corpus); other maps by their biggest nodes."""
    members: dict[int, list] = defaultdict(list)
    for node, d in G.nodes(data=True):
        if d.get("cluster"):
            members[d["cluster"]].append(node)
    if kind == "coupling":
        by_id = {r.id: r for r in corpus}
        df = Counter(k.lower() for r in corpus for k in set(r.keywords))
        N = len(corpus)
        out = {}
        for c, nodes in members.items():
            tf = Counter(k.lower() for n in nodes if n in by_id for k in set(by_id[n].keywords))
            scored = sorted(tf, key=lambda t: tf[t] * math.log((N + 1) / (df[t] + 1)), reverse=True)
            out[c] = ", ".join(scored[:n_terms])
        return out
    size = "citations" if kind in ("coupling", "cocitation") else "occurrences"
    return {c: ", ".join(str(G.nodes[n].get("label", n)) for n in sorted(nodes, key=lambda n: G.nodes[n].get(size, 0) or 0,
                                                                         reverse=True)[:n_terms])
            for c, nodes in members.items()}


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
    lines += ["", "**Start with `atlas.html`**: the whole analysis as one interactive report, with sentences written from your data.", ""]
    lines += ["", "**Interactive maps** (open in a browser, or `colab.show_explorer(...)`): "
              "`interactive/coupling.html`, `interactive/cocitation.html`, `interactive/keywords.html`"
              + (", `interactive/fronts_to_knowledge_bases.html`" if "crosstab" in res else "") + ". "
              "Move the sliders to choose thresholds; clusters and layout update live.", ""]
    for name in ("coupling", "cocitation", "keywords"):
        cn = res["cluster_names"].get(name, {})
        if cn:
            lines += [f"**{name.capitalize()} clusters:** " + "; ".join(f"{c}. {v}" for c, v in sorted(cn.items())[:10]), ""]
    lines += ["### Research-front clusters (bibliographic coupling)", "", res["clusters"].to_markdown(index=False), ""]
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
