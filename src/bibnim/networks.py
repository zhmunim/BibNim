"""Science mapping: co-citation, bibliographic coupling, co-authorship, co-word networks,
clustering, thematic maps and export to VOSviewer / Gephi."""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import networkx as nx
import pandas as pd

from .models import Corpus, Record, author_key
from .refs import record_keys


def doc_label(r: Record) -> str:
    first = author_key(r.authors[0]) if r.authors else "Anon"
    return f"{first} ({r.year or 'n.d.'})"


def _project(items_per_doc: list[list[str]], min_occurrences: int = 1) -> nx.Graph:
    """Generic co-occurrence projection: items appearing in the same document get linked.

    Edge 'weight' = number of documents shared; 'association' = weight / (occ_i * occ_j),
    the association-strength normalization used by VOSviewer.
    """
    occ = Counter(i for items in items_per_doc for i in set(items))
    keep = {k for k, v in occ.items() if v >= min_occurrences}
    G = nx.Graph()
    for k in keep:
        G.add_node(k, occurrences=occ[k])
    for items in items_per_doc:
        for a, b in combinations(sorted(set(items) & keep), 2):
            if G.has_edge(a, b):
                G[a][b]["weight"] += 1
            else:
                G.add_edge(a, b, weight=1)
    for a, b, d in G.edges(data=True):
        d["association"] = d["weight"] / (occ[a] * occ[b])
    return G


def cooccurrence(
    corpus: Corpus, field: str = "keywords", min_occurrences: int = 2,
    synonyms: dict[str, str] | None = None, stopwords: set[str] | None = None,
) -> nx.Graph:
    """Keyword co-occurrence (co-word) network: the conceptual structure of the field."""
    syn = {k.lower(): v.lower() for k, v in (synonyms or {}).items()}
    stop = {s.lower() for s in stopwords or set()}
    docs = []
    for r in corpus:
        terms = [syn.get(k.lower().strip(), k.lower().strip()) for k in getattr(r, field)]
        docs.append([t for t in terms if t and t not in stop])
    return _project(docs, min_occurrences)


def coauthorship(corpus: Corpus, unit: str = "author", min_documents: int = 1) -> nx.Graph:
    """Collaboration network. unit: 'author' | 'country' | 'institution' (social structure)."""
    if unit == "author":
        docs = [[author_key(a) for a in r.authors if a] for r in corpus]
    elif unit == "country":
        docs = [list(r.countries) for r in corpus]
    elif unit == "institution":
        docs = [list(r.affiliations) for r in corpus]
    else:
        raise ValueError("unit must be author, country or institution")
    return _project(docs, min_documents)


def cocitation(corpus: Corpus, min_citations: int = 2, top_n: int | None = None) -> nx.Graph:
    """Co-citation network of *cited references*: two references are linked when the same
    document cites both. Reveals the field's intellectual base (its roots)."""
    docs = [list(set(r.references)) for r in corpus]
    G = _project(docs, min_citations)
    nx.set_node_attributes(G, {n: d["occurrences"] for n, d in G.nodes(data=True)}, "citations")
    if top_n and G.number_of_nodes() > top_n:
        keep = sorted(G.nodes, key=lambda n: G.nodes[n]["citations"], reverse=True)[:top_n]
        G = G.subgraph(keep).copy()
    return G


def coupling(corpus: Corpus, min_shared: int = 1, min_global_citations: int = 0) -> nx.Graph:
    """Bibliographic coupling network of the *corpus documents*: linked when they cite the
    same references. Reveals the research front (current streams)."""
    docs = [r for r in corpus if r.references and r.cited_by >= min_global_citations]
    citing: dict[str, list[str]] = defaultdict(list)
    for r in docs:
        for ref in set(r.references):
            citing[ref].append(r.id)
    shared: Counter = Counter()
    for ids in citing.values():
        if len(ids) > 1:
            shared.update(combinations(sorted(ids), 2))
    G = nx.Graph()
    nref = {r.id: len(set(r.references)) for r in docs}
    for r in docs:
        G.add_node(r.id, label=doc_label(r), title=r.title, year=r.year, citations=r.cited_by)
    for (a, b), w in shared.items():
        if w >= min_shared:
            # Salton's cosine normalization: shared / sqrt(refs_a * refs_b)
            G.add_edge(a, b, weight=w, cosine=w / (nref[a] * nref[b]) ** 0.5)
    G.remove_nodes_from([n for n in list(G.nodes) if G.degree(n) == 0])
    return G


def citation_network(corpus: Corpus) -> nx.DiGraph:
    """Direct citations among corpus documents (A -> B means A cites B); basis of a historiograph."""
    index = {k.lower(): r.id for r in corpus for k in record_keys(r)}
    G = nx.DiGraph()
    for r in corpus:
        G.add_node(r.id, label=doc_label(r), title=r.title, year=r.year, citations=r.cited_by)
    for r in corpus:
        for ref in r.references:
            tgt = index.get(ref.lower())
            if tgt and tgt != r.id:
                G.add_edge(r.id, tgt)
    return G


def cluster(G: nx.Graph, resolution: float = 1.0, seed: int = 42, weight: str = "weight") -> dict[str, int]:
    """Louvain community detection. Clusters are numbered 1, 2, ... by size and stored on each node."""
    if G.number_of_nodes() == 0:
        return {}
    comms = nx.community.louvain_communities(G, weight=weight, resolution=resolution, seed=seed)
    comms = sorted(comms, key=lambda c: (-len(c), min(map(str, c))))
    membership = {n: i for i, c in enumerate(comms, 1) for n in c}
    nx.set_node_attributes(G, membership, "cluster")
    return membership


def node_table(G: nx.Graph) -> pd.DataFrame:
    """Centrality measures per node (degree, strength, PageRank, betweenness)."""
    if G.number_of_nodes() == 0:
        return pd.DataFrame()
    pr = nx.pagerank(G, weight="weight")
    btw = nx.betweenness_centrality(G, k=min(500, G.number_of_nodes()), seed=42) if G.number_of_nodes() > 2 else {}
    rows = []
    for n, d in G.nodes(data=True):
        rows.append({
            "node": n, "label": d.get("label", n), **{k: v for k, v in d.items() if k not in ("label",)},
            "degree": G.degree(n), "strength": G.degree(n, weight="weight"),
            "pagerank": round(pr[n], 6), "betweenness": round(btw.get(n, 0.0), 6),
        })
    df = pd.DataFrame(rows)
    sort = [c for c in ("cluster", "strength") if c in df.columns]
    return df.sort_values(sort, ascending=[c == "cluster" for c in sort]).reset_index(drop=True)


def cluster_crosstab(coupling_graph: nx.Graph, cocitation_graph: nx.Graph, corpus: Corpus) -> pd.DataFrame:
    """Link research fronts to knowledge bases.

    Rows: bibliographic-coupling clusters (groups of corpus documents).
    Columns: co-citation clusters (groups of cited references).
    Cell: how many references from that co-citation cluster the coupling cluster cites.
    Used together, the two methods show which intellectual roots each current stream builds on.
    """
    cc = nx.get_node_attributes(cocitation_graph, "cluster")
    bc = nx.get_node_attributes(coupling_graph, "cluster")
    if not cc or not bc:
        raise ValueError("Run cluster() on both graphs first")
    by_id = {r.id: r for r in corpus}
    counts: dict[int, Counter] = defaultdict(Counter)
    for doc_id, c in bc.items():
        for ref in set(by_id[doc_id].references):
            if ref in cc:
                counts[c][cc[ref]] += 1
    df = pd.DataFrame(counts).T.fillna(0).astype(int).sort_index()
    df = df.reindex(sorted(df.columns), axis=1)
    df.index.name = "coupling_cluster"
    df.columns = [f"cocitation_{c}" for c in df.columns]
    return df


def thematic_map(corpus: Corpus, field: str = "keywords", min_occurrences: int = 3,
                 resolution: float = 1.0, labels_per_theme: int = 3) -> tuple[pd.DataFrame, nx.Graph]:
    """Strategic diagram (Callon et al., 1991): themes from co-word clusters placed by
    centrality (links to other themes) and density (internal cohesion).

    Quadrants: motor (high/high), niche (low centrality, high density),
    emerging or declining (low/low), basic (high centrality, low density).
    """
    G = cooccurrence(corpus, field=field, min_occurrences=min_occurrences)
    cluster(G, resolution=resolution, weight="association")
    members: dict[int, list[str]] = defaultdict(list)
    for n, c in nx.get_node_attributes(G, "cluster").items():
        members[c].append(n)
    rows = []
    for c, nodes in members.items():
        if len(nodes) < 2:
            continue
        s = set(nodes)
        internal = sum(d["association"] for a, b, d in G.edges(nodes, data=True) if a in s and b in s)
        external = sum(d["association"] for a, b, d in G.edges(nodes, data=True) if (a in s) != (b in s))
        top = sorted(nodes, key=lambda n: G.nodes[n]["occurrences"], reverse=True)
        rows.append({
            "theme": c, "label": "; ".join(top[:labels_per_theme]), "size": len(nodes),
            "occurrences": sum(G.nodes[n]["occurrences"] for n in nodes),
            "centrality": external * 10, "density": internal / len(nodes) * 100,
            "keywords": "; ".join(top),
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return df, G
    mc, md = df["centrality"].median(), df["density"].median()
    df["quadrant"] = [
        ("Motor themes" if c >= mc else "Niche themes") if d >= md
        else ("Basic themes" if c >= mc else "Emerging or declining themes")
        for c, d in zip(df["centrality"], df["density"])
    ]
    return df.sort_values("occurrences", ascending=False).reset_index(drop=True), G


# --- export ----------------------------------------------------------------------
def to_vosviewer(G: nx.Graph, map_path: str | Path, network_path: str | Path, weight: str = "weight") -> None:
    """Write VOSviewer map + network files (open via 'Create > Create a map based on network data')."""
    ids = {n: i for i, n in enumerate(G.nodes, 1)}
    rows = []
    for n, d in G.nodes(data=True):
        rows.append({
            "id": ids[n], "label": d.get("label", n),
            "weight<Occurrences>": d.get("occurrences", d.get("citations", G.degree(n))),
            "cluster": d.get("cluster", 1),
        })
    pd.DataFrame(rows).to_csv(map_path, sep="\t", index=False)
    with Path(network_path).open("w", encoding="utf-8") as fh:
        for a, b, d in G.edges(data=True):
            fh.write(f"{ids[a]}\t{ids[b]}\t{d.get(weight, 1)}\n")


def _clean_attributes(G: nx.Graph) -> nx.Graph:
    """Make node and edge attributes safe for GEXF/GraphML: drop empty values, and turn an
    attribute into text when its values mix types (e.g. a year that is missing for some records)."""
    H = G.copy()
    for items in (list(H.nodes(data=True)), [(e[:2], e[2]) for e in H.edges(data=True)]):
        kinds: dict[str, set] = {}
        for _, d in items:
            for k, v in list(d.items()):
                if v is None or v == "" or (isinstance(v, float) and v != v):
                    del d[k]
                    continue
                if hasattr(v, "item"):  # numpy scalar -> Python scalar
                    v = d[k] = v.item()
                if not isinstance(v, (str, int, float, bool)):
                    v = d[k] = str(v)
                kinds.setdefault(k, set()).add(type(v))
        mixed = {k for k, t in kinds.items() if len(t) > 1}
        for _, d in items:
            for k in mixed & d.keys():
                d[k] = str(d[k])
    return H


def to_gephi(G: nx.Graph, path: str | Path) -> None:
    """Write .gexf or .graphml for Gephi / Cytoscape."""
    H = _clean_attributes(G)
    path = Path(path)
    (nx.write_graphml if path.suffix == ".graphml" else nx.write_gexf)(H, path)
