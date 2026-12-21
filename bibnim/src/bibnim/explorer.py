"""Interactive network explorer: one self-contained HTML file per map.

The file works offline, in Google Colab, Jupyter and any browser, and can be shared as is.
Users choose the thresholds with sliders; every change re-clusters (Louvain) and re-lays out
(ForceAtlas2) the map in the browser. Nodes can be coloured by cluster, by (mean) publication
year or by citation impact, and every map lists bridge nodes and recent topics.

    from bibnim.explorer import build_explorer
    build_explorer(corpus, "keywords", "keywords.html")     # or "coupling", "cocitation"
"""

from __future__ import annotations

import html
import json
import math
from collections import Counter, defaultdict
from datetime import date
from importlib import resources
from itertools import combinations
from pathlib import Path

import networkx as nx

from .metrics import local_citations
from .models import Corpus, Record, author_key
from .refs import record_keys

KINDS = ("coupling", "cocitation", "keywords")
TARGET_NODES = 120  # default number of nodes shown


def _asset(name: str) -> str:
    return resources.files("bibnim").joinpath("static", name).read_text(encoding="utf-8")


# --- labels ------------------------------------------------------------------------
def reference_labels(corpus: Corpus) -> dict[str, str]:
    """Readable labels for cited-reference keys ('Porter M (1990)' instead of a DOI)."""
    labels: dict[str, str] = {}
    for r in corpus:  # works in the corpus, by any of their keys
        if r.authors and r.year:
            lab = f"{author_key(r.authors[0])} ({r.year})"
            for k in record_keys(r):
                labels.setdefault(k, lab)
    for r in corpus:  # author-year-volume-page aliases learnt from WoS references
        for comp, doi in r.ref_aliases.items():
            if doi not in labels:
                labels[doi] = _composite_label(comp)
    return labels


def _composite_label(key: str) -> str:
    parts = [p.strip() for p in key.split(",")]
    if len(parts) >= 2 and parts[1].isdigit():
        name = " ".join(w.capitalize() if len(w) > 1 else w for w in parts[0].split())
        return f"{name} ({parts[1]})"
    return key[:60]


def ref_label(key: str, labels: dict[str, str]) -> str:
    if key in labels:
        return labels[key]
    if ", V" in key and ", P" in key:
        return _composite_label(key)
    return key if len(key) <= 60 else key[:57] + "…"


# --- helpers -------------------------------------------------------------------------
def _cites_per_year(r: Record) -> float | None:
    if not r.year:
        return None
    return round(r.cited_by / max(1, date.today().year - r.year + 1), 2)


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def _keyword_field(corpus: Corpus) -> str:
    with_kw = sum(bool(r.keywords) for r in corpus)
    return "keywords" if with_kw >= 0.3 * max(1, len(corpus)) else "index_keywords"


def _default_threshold(values: list[int], target: int, floor: int = 1) -> int:
    """Smallest threshold that keeps about `target` items."""
    vs = sorted(values, reverse=True)
    if len(vs) <= target:
        return max(floor, min(vs) if vs else floor)
    return max(floor, vs[target - 1])


def _cap_edges(edges: dict[tuple[int, int], int], cap: int = 60000) -> tuple[dict[tuple[int, int], int], int]:
    """Keep the strongest links so the file stays small: every link whose weight reaches the
    floor weight that leaves at most `cap` links. Returns (links, floor)."""
    if len(edges) <= cap:
        return edges, 1
    counts = Counter(edges.values())
    kept, floor = 0, max(counts) + 1
    for w in sorted(counts, reverse=True):
        if kept + counts[w] > cap:
            break
        kept += counts[w]
        floor = w
    if kept == 0:  # a single weight level is already too many: keep an arbitrary but fixed subset
        top = sorted(edges.items(), key=lambda kv: (-kv[1], kv[0]))[:cap]
        return dict(top), top[-1][1]
    return {e: w for e, w in edges.items() if w >= floor}, floor


def shared_references(ref_lists: list[list[str]], top_k: int | None = None, min_shared: int = 1) -> dict[tuple[int, int], int]:
    """Bibliographic coupling strengths (shared references) for every pair of documents, computed as a
    sparse matrix product, so thousands of documents take seconds. top_k keeps each document's strongest links."""
    import numpy as np
    from scipy import sparse

    vocab: dict[str, int] = {}
    rows, cols = [], []
    for i, refs in enumerate(ref_lists):
        for ref in set(refs):
            rows.append(i)
            cols.append(vocab.setdefault(ref, len(vocab)))
    if not rows:
        return {}
    A = sparse.csr_matrix((np.ones(len(rows), dtype=np.int32), (rows, cols)), shape=(len(ref_lists), len(vocab)))
    S = (A @ A.T).tocsr()
    S.setdiag(0)
    S.eliminate_zeros()
    out: dict[tuple[int, int], int] = {}
    for i in range(S.shape[0]):
        start, end = S.indptr[i], S.indptr[i + 1]
        js, ws = S.indices[start:end], S.data[start:end]
        if top_k and len(ws) > top_k:
            keep = np.argpartition(-ws, top_k - 1)[:top_k]
            js, ws = js[keep], ws[keep]
        for j, w in zip(js.tolist(), ws.tolist()):
            if w >= min_shared:
                out[(i, j) if i < j else (j, i)] = int(w)
    return out


def _seed_positions(n: int, edges: dict[tuple[int, int], float]) -> list[tuple[float, float]]:
    G = nx.Graph()
    G.add_nodes_from(range(n))
    G.add_weighted_edges_from((a, b, w) for (a, b), w in edges.items())
    try:
        pos = nx.forceatlas2_layout(G, max_iter=60, weight="weight", seed=42, scaling_ratio=4.0)
    except (AttributeError, TypeError):  # networkx < 3.4
        pos = nx.spring_layout(G, seed=42, iterations=40)
    xs = [p[0] for p in pos.values()] or [0]
    ys = [p[1] for p in pos.values()] or [0]
    sx = (max(xs) - min(xs)) or 1
    sy = (max(ys) - min(ys)) or 1
    x0, y0 = float(min(xs)), float(min(ys))
    return [(round(200 * (float(pos[i][0]) - x0) / float(sx) - 100, 3), round(200 * (float(pos[i][1]) - y0) / float(sy) - 100, 3))
            for i in range(n)]


def _floor_help(floor: int) -> str:
    return "" if floor <= 1 else f"Links weaker than {floor} are not stored in this file, to keep it fast. Rebuild with fewer nodes to see them."


def _max_nodes_control(n: int, label: str, help_: str, default: int = 250) -> dict:
    n = max(n, 1)
    step = 1 if n <= 100 else 5
    lo = min(10, n)
    value = min(n, default)
    if step > 1:
        value = lo + ((value - lo) // step) * step
        n = lo + -(-(n - lo) // step) * step  # round the maximum up to the step grid
    return {"key": "maxNodes", "label": label, "min": lo, "max": n, "step": step, "value": value, "help": help_}


def _doc_entry(r: Record) -> dict:
    return {"t": r.title, "y": r.year, "a": author_key(r.authors[0]) if r.authors else "", "doi": r.doi}


# --- payloads ------------------------------------------------------------------------
def _payload_keywords(corpus: Corpus, max_nodes: int, field: str | None) -> dict:
    field = field or _keyword_field(corpus)
    docs = [r for r in corpus if getattr(r, field)]
    terms_per_doc = [list(dict.fromkeys(k.lower().strip() for k in getattr(r, field) if k.strip())) for r in docs]
    occ = Counter(t for ts in terms_per_doc for t in ts)
    cand = [t for t, c in occ.most_common() if c >= (2 if len(occ) > 300 else 1)][:max_nodes]
    index = {t: i for i, t in enumerate(cand)}
    edges: Counter = Counter()
    docs_of: dict[int, list[int]] = defaultdict(list)
    for d, ts in enumerate(terms_per_doc):
        ids = sorted(index[t] for t in ts if t in index)
        for i in ids:
            docs_of[i].append(d)
        edges.update(combinations(ids, 2))
    edges, floor = _cap_edges(dict(edges))
    doc_table, doc_index = [], {}

    def doc_ref(d):
        if d not in doc_index:
            doc_index[d] = len(doc_table)
            doc_table.append(_doc_entry(docs[d]))
        return doc_index[d]

    nodes = []
    for i, t in enumerate(cand):
        ds = docs_of[i]
        years = [docs[d].year for d in ds]
        top = sorted(ds, key=lambda d: docs[d].cited_by, reverse=True)[:5]
        nodes.append({
            "id": t, "label": t, "m": occ[t], "year": _mean(years),
            "impact": _mean([_cites_per_year(docs[d]) for d in ds]),
            "docs": [doc_ref(d) for d in top],
            "info": [["First used", str(min((y for y in years if y), default="–"))],
                     ["Mean citations per year", str(_mean([_cites_per_year(docs[d]) for d in ds]) or "–")]],
        })
    E = [[a, b, w, round(w / (occ[cand[a]] * occ[cand[b]]) * 1000, 4)] for (a, b), w in edges.items()]
    occs = [n["m"] for n in nodes]
    return {
        "kind": "keywords", "title": "Keyword co-occurrence map",
        "subtitle": f"Conceptual structure: {'author' if field == 'keywords' else 'database'} keywords of {len(docs):,} documents, linked when used together.",
        "nodeNoun": "keywords", "edgeNoun": "co-occurrences", "metricLabel": "Occurrences", "metricKey": "occurrences",
        "docsTitle": "Most cited documents using it", "nodes": nodes, "edges": E, "docs": doc_table,
        "controls": [
            {"key": "minNode", "label": "Min. occurrences of a keyword", "min": 1, "max": max(occs or [1]), "step": 1,
             "value": _default_threshold(occs, TARGET_NODES, 2), "help": "Keywords used in fewer documents are hidden."},
            {"key": "minEdge", "label": "Min. co-occurrences of a link", "min": floor, "max": max([e[2] for e in E] or [floor]), "step": 1, "value": floor,
             "help": _floor_help(floor)},
            _max_nodes_control(len(nodes), "Max. keywords shown", "The most frequent keywords are kept."),
            {"key": "resolution", "label": "Cluster resolution", "min": 0.2, "max": 3, "step": 0.1, "value": 1.0,
             "help": "Higher = more, smaller clusters."},
        ],
        "colorOptions": [{"key": "cluster", "label": "Cluster"},
                         {"key": "year", "label": "Year", "legend": "Mean publication year of the documents using the keyword"},
                         {"key": "impact", "label": "Impact", "legend": "Mean citations per year of the documents using it"}],
        "sizeOptions": [{"key": "m", "label": "Occurrences"}, {"key": "degree", "label": "Number of links"}],
        "normOptions": [{"key": "assoc", "label": "Association", "help": "Association strength (as in VOSviewer): links are corrected for how common each keyword is."},
                        {"key": "raw", "label": "Raw counts", "help": "Number of documents in which the two keywords appear together."}],
        "defaultNorm": "assoc", "linlog": False,
        "bridgeHelp": "Keywords whose links spread across several clusters: concepts that connect themes.",
        "recentTitle": "Most recent keywords", "recentHelp": "Highest mean publication year among the keywords shown: candidate emerging topics.",
    }


def _payload_cocitation(corpus: Corpus, max_nodes: int) -> dict:
    labels = reference_labels(corpus)
    docs = [r for r in corpus if r.references]
    refs_per_doc = [list(dict.fromkeys(r.references)) for r in docs]
    cnt = Counter(k for refs in refs_per_doc for k in refs)
    cand = [k for k, c in cnt.most_common() if c >= 2][:max_nodes]
    index = {k: i for i, k in enumerate(cand)}
    edges: Counter = Counter()
    citers: dict[int, list[int]] = defaultdict(list)
    for d, refs in enumerate(refs_per_doc):
        ids = sorted(index[k] for k in refs if k in index)
        for i in ids:
            citers[i].append(d)
        edges.update(combinations(ids, 2))
    edges, floor = _cap_edges(dict(edges))
    doc_table, doc_index = [], {}

    def doc_ref(d):
        if d not in doc_index:
            doc_index[d] = len(doc_table)
            doc_table.append(_doc_entry(docs[d]))
        return doc_index[d]

    nodes = []
    for i, k in enumerate(cand):
        ys = [docs[d].year for d in citers[i]]
        link = f'<a href="https://doi.org/{html.escape(k)}" target="_blank" rel="noopener">{html.escape(k)}</a>' if k.startswith("10.") else html.escape(k)
        top = sorted(citers[i], key=lambda d: docs[d].cited_by, reverse=True)[:5]
        nodes.append({
            "id": k, "label": ref_label(k, labels), "m": cnt[k], "year": _mean(ys),
            "docs": [doc_ref(d) for d in top],
            "info": [["Reference", link], ["Cited from", f"{min((y for y in ys if y), default='–')} to {max((y for y in ys if y), default='–')}"]],
        })
    E = [[a, b, w, round(w / (cnt[cand[a]] * cnt[cand[b]]) * 1000, 4)] for (a, b), w in edges.items()]
    cs = [n["m"] for n in nodes]
    return {
        "kind": "cocitation", "title": "Co-citation map",
        "subtitle": f"Knowledge base: works cited by {len(docs):,} documents, linked when cited together.",
        "nodeNoun": "cited works", "edgeNoun": "co-citations", "metricLabel": "Times cited in this corpus", "metricKey": "local_citations",
        "docsTitle": "Most cited documents citing it", "nodes": nodes, "edges": E, "docs": doc_table,
        "controls": [
            {"key": "minNode", "label": "Min. citations of a work", "min": 2, "max": max(cs or [2]), "step": 1,
             "value": _default_threshold(cs, TARGET_NODES, 2), "help": "Number of corpus documents that cite the work."},
            {"key": "minEdge", "label": "Min. co-citations of a link", "min": floor, "max": max([e[2] for e in E] or [floor]), "step": 1, "value": floor,
             "help": _floor_help(floor)},
            _max_nodes_control(len(nodes), "Max. works shown", "The most cited works are kept."),
            {"key": "resolution", "label": "Cluster resolution", "min": 0.2, "max": 3, "step": 0.1, "value": 1.0,
             "help": "Higher = more, smaller clusters."},
        ],
        "colorOptions": [{"key": "cluster", "label": "Cluster"},
                         {"key": "year", "label": "Cited when", "legend": "Mean publication year of the documents citing the work"}],
        "sizeOptions": [{"key": "m", "label": "Times cited"}, {"key": "degree", "label": "Number of links"}],
        "normOptions": [{"key": "assoc", "label": "Association", "help": "Association strength: co-citations corrected for how often each work is cited."},
                        {"key": "raw", "label": "Raw counts", "help": "Number of documents citing both works."}],
        "defaultNorm": "assoc", "linlog": False,
        "bridgeHelp": "Works co-cited with several clusters: foundations shared by different traditions.",
        "recentTitle": "Works cited most recently", "recentHelp": "Works whose citing documents are the most recent: roots that are gaining attention now.",
    }


def _payload_coupling(corpus: Corpus, max_nodes: int) -> dict:
    docs = [r for r in corpus if r.references]
    docs.sort(key=lambda r: r.cited_by, reverse=True)
    docs = docs[:max_nodes]
    lc = local_citations(corpus)
    shared = shared_references([r.references for r in docs])
    nref = [len(set(r.references)) for r in docs]
    edges, floor = _cap_edges(shared)
    field = _keyword_field(corpus)
    vocab, vindex, df = [], {}, Counter()
    nodes = []
    for i, r in enumerate(docs):
        kws = list(dict.fromkeys(k.lower() for k in getattr(r, field)))[:8]
        ids = []
        for k in kws:
            if k not in vindex:
                vindex[k] = len(vocab)
                vocab.append(k)
            ids.append(vindex[k])
        df.update(set(ids))
        authors = "; ".join(r.authors[:3]) + (" et al." if len(r.authors) > 3 else "")
        link = f'<a href="https://doi.org/{html.escape(r.doi)}" target="_blank" rel="noopener">{html.escape(r.doi)}</a>' if r.doi else "–"
        nodes.append({
            "id": r.id, "label": f"{author_key(r.authors[0]) if r.authors else 'Anon'} ({r.year or 'n.d.'})",
            "title": r.title, "m": r.cited_by, "local": lc.get(r.id, 0), "year": r.year, "impact": _cites_per_year(r), "kw": ids,
            "info": [["Authors", html.escape(authors)], ["Source", html.escape(r.source)], ["Year", str(r.year or "–")],
                     ["Local citations", str(lc.get(r.id, 0))], ["References", str(nref[i])], ["DOI", link],
                     ["Keywords", html.escape("; ".join(kws[:6]))]],
        })
    E = [[a, b, w, round(w / math.sqrt(nref[a] * nref[b]) * 100, 4)] for (a, b), w in edges.items()]
    cites = [n["m"] for n in nodes]
    ws = sorted((e[2] for e in E), reverse=True)
    default_edge = ws[min(len(ws) - 1, 6 * TARGET_NODES)] if ws else 1
    return {
        "kind": "coupling", "title": "Bibliographic coupling map",
        "subtitle": f"Research fronts: {len(docs):,} documents, linked when they cite the same works.",
        "nodeNoun": "documents", "edgeNoun": "shared references", "metricLabel": "Global citations", "metricKey": "global_citations",
        "docsTitle": "", "nodes": nodes, "edges": E, "docs": [], "vocab": vocab, "vocabDf": {str(k): v for k, v in df.items()},
        "nDocs": len(docs),
        "controls": [
            {"key": "minNode", "label": "Min. citations of a document", "min": 0, "max": max(cites or [0]), "step": 1,
             "value": _default_threshold(cites, max(TARGET_NODES, 150), 0), "help": "Global citations, as reported by the databases."},
            {"key": "minEdge", "label": "Min. shared references of a link", "min": floor, "max": max(ws or [floor]), "step": 1,
             "value": max(floor, default_edge), "help": _floor_help(floor)},
            _max_nodes_control(len(nodes), "Max. documents shown", "The most cited documents are kept.", default=300),
            {"key": "resolution", "label": "Cluster resolution", "min": 0.2, "max": 3, "step": 0.1, "value": 1.0,
             "help": "Higher = more, smaller clusters."},
        ],
        "colorOptions": [{"key": "cluster", "label": "Cluster"},
                         {"key": "year", "label": "Year", "legend": "Publication year"},
                         {"key": "impact", "label": "Impact", "legend": "Citations per year since publication"}],
        "sizeOptions": [{"key": "m", "label": "Global citations"}, {"key": "local", "label": "Local citations"}, {"key": "degree", "label": "Number of links"}],
        "normOptions": [{"key": "assoc", "label": "Cosine", "help": "Shared references divided by the geometric mean of the two reference lists (Salton's cosine)."},
                        {"key": "raw", "label": "Raw counts", "help": "Number of shared references."}],
        "defaultNorm": "assoc", "linlog": False,
        "bridgeHelp": "Documents that draw on several research fronts at once: integrative or boundary-spanning work.",
        "recentTitle": "Most recent documents", "recentHelp": "The newest documents in the map, where the front is moving.",
    }


def explorer_payload(corpus: Corpus, kind: str, max_nodes: int = 1500, field: str | None = None) -> dict:
    if kind == "keywords":
        p = _payload_keywords(corpus, max_nodes, field)
    elif kind == "cocitation":
        p = _payload_cocitation(corpus, max_nodes)
    elif kind == "coupling":
        p = _payload_coupling(corpus, min(max_nodes, 1000))
    else:
        raise ValueError(f"kind must be one of {KINDS}")
    pos = _seed_positions(len(p["nodes"]), {(e[0], e[1]): e[3] for e in p["edges"]})
    for n, (x, y) in zip(p["nodes"], pos):
        n["x"], n["y"] = x, y
    rng = {}
    for key in ("year", "impact"):
        vals = [n[key] for n in p["nodes"] if n.get(key) is not None]
        if vals:
            vals.sort()
            lo, hi = vals[int(0.05 * (len(vals) - 1))], vals[int(0.95 * (len(vals) - 1))]
            rng[key] = [lo, hi if hi > lo else lo + 1]
    p["ranges"] = rng
    p["maxima"] = {k: max([n.get(k) or 0 for n in p["nodes"]] or [1]) or 1 for k in ("m", "local")}
    p["fileStem"] = f"bibnim_{kind}"
    return p


def build_explorer(corpus: Corpus, kind: str, path: str | Path | None = None, title: str | None = None,
                   max_nodes: int = 1500, field: str | None = None) -> str:
    """Write a self-contained interactive explorer for one map and return the HTML.

    kind: 'coupling' (research fronts), 'cocitation' (knowledge base) or 'keywords' (conceptual structure).
    max_nodes caps how many nodes the file holds (the sliders choose how many are shown).
    """
    p = explorer_payload(corpus, kind, max_nodes=max_nodes, field=field)
    if title:
        p["title"] = title
    data = json.dumps(p, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = (_asset("explorer.html")
            .replace("__TITLE__", html.escape(p["title"]))
            .replace("/*__FONTS__*/", _asset("fonts.css"))
            .replace("/*__LIBS__*/", _asset("explorer-libs.min.js"))
            .replace("/*__DATA__*/", data))
    if path:
        Path(path).write_text(page, encoding="utf-8")
    return page
