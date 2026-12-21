"""The bibnim Atlas: a single-file, interactive report that tells the story of a research field.

Sections: overview, research fronts (bibliographic coupling map), knowledge-base strata (a
timeline of co-citation clusters, after CiteSpace's timeline view), bursts, fronts-to-roots
flows, themes, cluster profiles and a methods note. Every section opens with sentences written
from the data, and every figure can be downloaded as SVG.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from datetime import date
from importlib import resources
from pathlib import Path

import networkx as nx

from . import figures, metrics
from .explorer import reference_labels
from .models import Corpus, author_key
from .temporal import (bursts, cocitation_cluster_texts, coupling_cluster_texts, llr_labels, modularity,
                       publication_year, silhouette)

PALETTE = ["#2F6FAE", "#C8902E", "#3E8E5A", "#7A4E9C", "#B5523B", "#1F9AB5", "#C9688E", "#7D8A2E"]


def _version() -> str:
    try:
        from importlib.metadata import version
        return version("bibnim")
    except Exception:  # noqa: BLE001
        return ""


def _clean(o):
    """Replace NaN/inf by None so the payload is valid JSON."""
    if isinstance(o, float):
        return None if (o != o or o in (float("inf"), float("-inf"))) else o
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if hasattr(o, "item"):
        return _clean(o.item())
    return o


def _asset(name: str) -> str:
    return resources.files("bibnim").joinpath("static", name).read_text(encoding="utf-8")


def _fmt_list(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _pct(a, b) -> int:
    return round(100 * a / b) if b else 0


def _norm_positions(pos: dict) -> dict:
    if not pos:
        return {}
    xs = [float(p[0]) for p in pos.values()]
    ys = [float(p[1]) for p in pos.values()]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    sx, sy = (x1 - x0) or 1, (y1 - y0) or 1
    return {n: (round((float(p[0]) - x0) / sx, 4), round((float(p[1]) - y0) / sy, 4)) for n, p in pos.items()}


def _quality_word(s: float) -> str:
    if s != s:  # nan
        return "not measurable"
    return "clearly separated" if s >= 0.7 else ("reasonably separated" if s >= 0.5 else "overlapping")


def atlas_payload(corpus: Corpus, res: dict, title: str = "Research landscape", max_map_nodes: int = 260,
                  max_strata_nodes: int = 160) -> dict:
    bc: nx.Graph = res["graphs"]["coupling"]
    cc: nx.Graph = res["graphs"]["cocitation"]
    years = [r.year for r in corpus if r.year]
    y0, y1 = (min(years), max(years)) if years else (None, None)
    annual = metrics.annual_production(corpus)
    by_id = {r.id: r for r in corpus}
    lc = metrics.local_citations(corpus)
    labels = reference_labels(corpus)

    # --- overview ---
    dbs = Counter(db for r in corpus for db in r.origin.split("+") if db)
    db_names = {"scopus": "Scopus", "wos": "Web of Science", "openalex": "OpenAlex", "bibtex": "BibTeX files", "ris": "RIS files"}
    summ = dict(zip(res["summary"]["Indicator"], res["summary"]["Value"]))
    peak = annual.loc[annual["documents"].idxmax()] if len(annual) else None
    growth = summ.get("Annual growth rate (%)")
    overview = (f"{len(corpus):,} documents published between {y0} and {y1}, merged from "
                f"{_fmt_list([db_names.get(d, d) for d, _ in dbs.most_common()])}. ")
    if isinstance(growth, (int, float)):
        overview += f"Output {'grew' if growth >= 0 else 'shrank'} by {abs(growth):.1f}% a year"
        if peak is not None:
            overview += f", peaking in {int(peak['year'])} with {int(peak['documents'])} documents"
        overview += ". "
    overview += (f"{summ.get('Authors', 0):,} authors from "
                 f"{len({c for r in corpus for c in r.countries})} countries wrote them, in {summ.get('Sources (journals, books, etc.)', 0)} sources.")

    # --- research fronts (coupling) ---
    f_sil, f_sil_all = silhouette(bc)
    f_q = modularity(bc)
    f_llr = llr_labels(coupling_cluster_texts(corpus, bc))
    f_names = {c: ", ".join(t[:3]) or res["cluster_names"]["coupling"].get(c, f"Front {c}") for c, t in f_llr.items()}
    members: dict[int, list[str]] = {}
    for n, d in bc.nodes(data=True):
        if d.get("cluster"):
            members.setdefault(d["cluster"], []).append(n)
    xt = res.get("crosstab")
    emerging = res.get("emerging")
    fronts = []
    for c in sorted(members):
        docs = [by_id[n] for n in members[c] if n in by_id]
        ys = [r.year for r in docs if r.year]
        top = sorted(docs, key=lambda r: (lc.get(r.id, 0), r.cited_by), reverse=True)[:6]
        roots = []
        if xt is not None and c in xt.index:
            row = xt.loc[c]
            tot = row.sum()
            for col, v in row.sort_values(ascending=False).items():
                if v > 0 and len(roots) < 3:
                    roots.append({"base": int(str(col).split("_")[-1]), "share": _pct(v, tot)})  # letter added below
        em = []
        if emerging is not None and len(emerging):
            em = emerging[emerging["cluster"] == c].head(6)[["keyword", "first_year"]].values.tolist()
        fronts.append({
            "id": c, "name": f_names.get(c, f"Front {c}"), "size": len(docs),
            "meanYear": round(sum(ys) / len(ys), 1) if ys else None, "silhouette": f_sil.get(c),
            "top": [{"t": r.title, "a": author_key(r.authors[0]) if r.authors else "", "y": r.year, "g": r.cited_by,
                     "l": lc.get(r.id, 0), "doi": r.doi} for r in top],
            "emerging": [{"k": k, "y": int(y)} for k, y in em], "roots": roots,
        })

    # map nodes (top by citations) with a fresh layout
    keep = sorted(bc, key=lambda n: bc.nodes[n].get("citations", 0), reverse=True)[:max_map_nodes]
    H = bc.subgraph(keep).copy()
    H.remove_nodes_from([n for n in list(H) if H.degree(n) == 0])
    pos = _norm_positions(figures.layout(H))
    idx = {n: i for i, n in enumerate(H)}
    map_nodes = [{"x": pos[n][0], "y": pos[n][1], "c": H.nodes[n].get("cluster"), "g": H.nodes[n].get("citations", 0),
                  "label": H.nodes[n].get("label", n), "t": H.nodes[n].get("title", ""), "yr": H.nodes[n].get("year"),
                  "doi": by_id[n].doi if n in by_id else ""} for n in H]
    medges = sorted(H.edges(data=True), key=lambda e: e[2].get("weight", 1), reverse=True)[:2500]
    map_edges = [[idx[a], idx[b], d.get("weight", 1)] for a, b, d in medges]

    # --- knowledge base strata (co-citation timeline) ---
    b_sil, b_sil_all = silhouette(cc)
    b_q = modularity(cc)
    b_llr = llr_labels(cocitation_cluster_texts(corpus, cc))
    ref_bursts = bursts(corpus, "references", labels=labels, top=40)
    burst_of = {r["item"]: r for r in ref_bursts.to_dict(orient="records")}
    keep = sorted(cc, key=lambda n: cc.nodes[n].get("citations", 0), reverse=True)[:max_strata_nodes]
    S = cc.subgraph(keep).copy()
    btw = nx.betweenness_centrality(cc, weight=None, normalized=True) if cc.number_of_nodes() > 2 else {}
    lanes = {}
    for n in S:
        c = S.nodes[n].get("cluster")
        if c:
            lanes.setdefault(c, []).append(n)
    lane_rows = []
    for c, ns in lanes.items():
        pys = [publication_year(n, S.nodes[n].get("label", "")) for n in ns]
        pys = [p for p in pys if p]
        lane_rows.append({"id": c, "name": ", ".join(b_llr.get(c, [])[:3]) or res["cluster_names"]["cocitation"].get(c, ""),
                          "classics": ", ".join(S.nodes[n].get("label", n) for n in sorted(ns, key=lambda n: S.nodes[n].get("citations", 0), reverse=True)[:3]),
                          "size": len(ns), "meanYear": round(sum(pys) / len(pys), 1) if pys else None, "silhouette": b_sil.get(c)})
    lane_rows.sort(key=lambda r: (r["meanYear"] or 9999))
    letter = {r["id"]: chr(65 + i) if i < 26 else str(r["id"]) for i, r in enumerate(lane_rows)}
    for r in lane_rows:
        r["letter"] = letter[r["id"]]
    sidx = {n: i for i, n in enumerate(S)}
    strata_nodes = []
    for n in S:
        lab = S.nodes[n].get("label", n)
        b = burst_of.get(n)
        strata_nodes.append({"label": lab, "year": publication_year(n, lab), "g": S.nodes[n].get("citations", 0),
                             "c": S.nodes[n].get("cluster"), "btw": round(btw.get(n, 0), 3),
                             "burst": [b["begin"], b["end"], b["strength"]] if b else None,
                             "doi": n if n.startswith("10.") else ""})
    sedges = sorted(S.edges(data=True), key=lambda e: e[2].get("weight", 1), reverse=True)[:900]
    strata_edges = [[sidx[a], sidx[b], d.get("weight", 1)] for a, b, d in sedges]

    # --- bursts ---
    kw_bursts = bursts(corpus, "keywords", top=30)
    last = y1

    def burst_rows(df):
        return [{"label": r["label"], "s": r["strength"], "b": int(r["begin"]), "e": int(r["end"]), "f": int(r["first"]),
                 "n": int(r["count"])} for r in df.to_dict(orient="records")]

    # --- flows, themes, bridges ---
    flows = None
    if xt is not None:
        flows = {"fronts": [int(i) for i in xt.index], "bases": [int(str(c).split("_")[-1]) for c in xt.columns],
                 "m": xt.values.astype(int).tolist()}
    tm = res.get("thematic_map")
    themes = [] if tm is None or tm.empty else tm[["label", "centrality", "density", "occurrences", "quadrant"]].round(3).to_dict(orient="records")
    bridges = {k: (v[["label", "cluster", "participation", "links"]].head(8).to_dict(orient="records") if len(v) else [])
               for k, v in res.get("bridges", {}).items() if k in ("keywords", "coupling", "cocitation")}

    # --- narrative ---
    nar = {"overview": overview}
    if fronts:
        big = max(fronts, key=lambda f: f["size"])
        young = max((f for f in fronts if f["meanYear"]), key=lambda f: f["meanYear"], default=None)
        nar["fronts"] = (f"The documents form {len(fronts)} research fronts: groups of papers that cite the same works. "
                         f"The largest, {big['name']}, holds {big['size']} documents ({_pct(big['size'], sum(f['size'] for f in fronts))}%). "
                         + (f"The youngest is {young['name']}, with a mean publication year of {young['meanYear']:.0f}. " if young else "")
                         + f"The fronts are {_quality_word(f_sil_all)} (mean silhouette {f_sil_all:.2f}, modularity {f_q:.2f}).")
    if lane_rows:
        dated = [r for r in lane_rows if r["meanYear"]]
        piv = sum(1 for n in strata_nodes if n["btw"] >= 0.1)
        nar["strata"] = (f"The field builds on {len(lane_rows)} intellectual traditions: groups of works that later papers cite together. "
                         + (f"The oldest centres on works published around {dated[0]['meanYear']:.0f} ({dated[0]['name']}); "
                            f"the most recent around {dated[-1]['meanYear']:.0f} ({dated[-1]['name']}). " if len(dated) > 1 else "")
                         + (f"{piv} works sit between traditions (betweenness centrality of 0.1 or more), drawn with a double ring. " if piv else "")
                         + f"Traditions are {_quality_word(b_sil_all)} (silhouette {b_sil_all:.2f}).")
    kb = burst_rows(kw_bursts)
    if kb:
        strongest = max(kb, key=lambda r: r["s"])
        ongoing = [r["label"] for r in kb if r["e"] == last]
        nar["bursts"] = (f"{len(kb)} keywords had a burst, a period of use well above their average. "
                         f"The strongest, “{strongest['label']}”, surged from {strongest['b']} to {strongest['e']}. "
                         + (f"Still bursting in {last}: {_fmt_list(['“' + o + '”' for o in ongoing[:6]])}. These are the field's current hot topics."
                            if ongoing else f"No keyword is bursting in {last}."))
    if flows:
        lines = []
        for i, f in enumerate(flows["fronts"]):
            row = flows["m"][i]
            tot = sum(row) or 1
            j = max(range(len(row)), key=lambda k: row[k])
            lines.append((f, flows["bases"][j], _pct(row[j], tot), sum(1 for v in row if v / tot >= 0.15)))
        integ = max(lines, key=lambda x: (x[3], -x[2]))
        nar["flows"] = " ".join(f"Front {f} draws {p}% of its references from tradition {letter.get(b, b)}." for f, b, p, _ in lines[:4])
        if integ[3] >= 2:
            nar["flows"] += f" Front {integ[0]} is the most integrative: {integ[3]} traditions each supply 15% or more of its references."
        else:
            nar["flows"] += " Each front relies mainly on one tradition: the fronts build on separate roots."
    if themes:
        motor = [t["label"].split("; ")[0] for t in themes if t["quadrant"] == "Motor themes"][:3]
        emerg = [t["label"].split("; ")[0] for t in themes if t["quadrant"].startswith("Emerging")][:3]
        nar["themes"] = ((f"Motor themes, central and well developed: {_fmt_list(motor)}. " if motor else "")
                         + (f"Emerging or declining themes: {_fmt_list(emerg)}. Check their burst history to tell which." if emerg else ""))
    if bridges.get("keywords"):
        nar["bridges"] = (f"Keywords that connect several themes: {_fmt_list([b['label'] for b in bridges['keywords'][:4]])}. "
                          "Concepts like these often carry an integrative contribution.")

    return {
        "title": title, "version": _version(), "generated": date.today().isoformat(),
        "meta": {"docs": len(corpus), "years": [y0, y1], "dbs": {db_names.get(k, k): v for k, v in dbs.items()},
                 "authors": summ.get("Authors"), "sources": summ.get("Sources (journals, books, etc.)"),
                 "growth": growth if isinstance(growth, (int, float)) else None},
        "annual": annual[["year", "documents"]].to_dict(orient="records"),
        "fronts": fronts, "map": {"nodes": map_nodes, "edges": map_edges},
        "strata": {"lanes": lane_rows, "nodes": strata_nodes, "edges": strata_edges},
        "bursts": {"keywords": kb, "references": burst_rows(ref_bursts.head(30)), "last": last},
        "flows": flows, "baseNames": {r["id"]: r["name"] for r in lane_rows}, "baseLetters": letter, "themes": themes, "bridges": bridges,
        "quality": {"frontsQ": f_q, "frontsS": f_sil_all, "basesQ": b_q, "basesS": b_sil_all},
        "narrative": nar, "palette": PALETTE,
    }


def build_atlas(corpus: Corpus, res: dict, path: str | Path, title: str = "Research landscape") -> str:
    """Write the Atlas report (one self-contained HTML file) and return its HTML."""
    p = atlas_payload(corpus, res, title=title)
    data = json.dumps(_clean(p), ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=str).replace("</", "<\\/")
    page = (_asset("atlas.html").replace("__TITLE__", html.escape(title))
            .replace("/*__FONTS__*/", _asset("fonts.css")).replace("/*__DATA__*/", data))
    Path(path).write_text(page, encoding="utf-8")
    return page
