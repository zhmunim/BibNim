"""Temporal and cluster-quality analyses inspired by CiteSpace (Chen, 2006):
citation and keyword bursts, cluster silhouette, log-likelihood cluster labels, and the data
for timeline ("strata") views of the knowledge base."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

import networkx as nx
import numpy as np
import pandas as pd

from .models import Corpus

# --- bursts (Kleinberg 2003, two-state batched model) -----------------------------------
def _kleinberg(r: list[int], d: list[int], s: float = 2.0, gamma: float = 1.0):
    """Return (states, per-step strength) for counts r out of totals d."""
    n = len(r)
    R, D = sum(r), sum(d)
    if R == 0 or D == 0 or n < 2:
        return [0] * n, [0.0] * n
    p0 = R / D
    if p0 >= 0.95:  # used almost everywhere: nothing can burst above that
        return [0] * n, [0.0] * n
    p0 = max(p0, 1e-9)
    p1 = min(0.9999, s * p0)

    def cost(p, rt, dt):
        if dt == 0:
            return 0.0
        return -(rt * math.log(p) + (dt - rt) * math.log(1 - p))

    trans = gamma * math.log(n)
    INF = float("inf")
    C = [[INF, INF] for _ in range(n)]
    back = [[0, 0] for _ in range(n)]
    C[0][0] = cost(p0, r[0], d[0])
    C[0][1] = cost(p1, r[0], d[0]) + trans
    for t in range(1, n):
        c0, c1 = cost(p0, r[t], d[t]), cost(p1, r[t], d[t])
        # to state 0 (going down is free)
        if C[t - 1][0] <= C[t - 1][1]:
            C[t][0], back[t][0] = C[t - 1][0] + c0, 0
        else:
            C[t][0], back[t][0] = C[t - 1][1] + c0, 1
        # to state 1 (going up costs `trans`)
        up, stay = C[t - 1][0] + trans, C[t - 1][1]
        C[t][1], back[t][1] = (stay + c1, 1) if stay <= up else (up + c1, 0)
    state = 0 if C[-1][0] <= C[-1][1] else 1
    states = [0] * n
    for t in range(n - 1, -1, -1):
        states[t] = state
        state = back[t][state]
    strength = [cost(p0, r[t], d[t]) - cost(p1, r[t], d[t]) for t in range(n)]
    return states, strength


def bursts(corpus: Corpus, kind: str = "keywords", min_count: int = 3, s: float = 2.0, gamma: float = 1.0,
           top: int = 25, labels: dict | None = None) -> pd.DataFrame:
    """Detect bursts: periods when a keyword (kind='keywords') or a cited reference
    (kind='references') is used much more often than its average.

    Returns one row per burst: label, strength, begin, end, first year, total count.
    `strength` is the log-likelihood gain of the burst state (as reported by CiteSpace).
    """
    years = sorted({r.year for r in corpus if r.year})
    if len(years) < 3:
        return pd.DataFrame(columns=["item", "label", "strength", "begin", "end", "first", "count"])
    y0, y1 = years[0], years[-1]
    span = list(range(y0, y1 + 1))
    docs = [r for r in corpus if r.year]
    if kind == "references":
        docs = [r for r in docs if r.references]
    totals = Counter(r.year for r in docs)
    d = [totals.get(y, 0) for y in span]
    per_item: dict[str, Counter] = defaultdict(Counter)
    for r in docs:
        items = {k.lower().strip() for k in r.keywords} if kind == "keywords" else set(r.references)
        for it in items:
            per_item[it][r.year] += 1
    rows = []
    for it, cnt in per_item.items():
        total = sum(cnt.values())
        if total < min_count:
            continue
        r_ = [cnt.get(y, 0) for y in span]
        states, strength = _kleinberg(r_, d, s=s, gamma=gamma)
        t = 0
        while t < len(span):
            if states[t] == 1:
                start = t
                while t < len(span) and states[t] == 1:
                    t += 1
                st = sum(strength[start:t])
                if st > 0:
                    rows.append({"item": it, "label": (labels or {}).get(it, it), "strength": round(st, 2),
                                 "begin": span[start], "end": span[t - 1], "first": min(cnt), "count": total})
            else:
                t += 1
    df = pd.DataFrame(rows, columns=["item", "label", "strength", "begin", "end", "first", "count"])
    if df.empty:
        return df
    df = df.sort_values("strength", ascending=False).drop_duplicates("item").head(top)
    return df.sort_values(["begin", "strength"], ascending=[True, False]).reset_index(drop=True)


# --- cluster quality -----------------------------------------------------------------------
def silhouette(G: nx.Graph, weight: str = "weight") -> tuple[dict[int, float], float]:
    """Mean silhouette per cluster and overall (Rousseeuw 1987), using 1 - cosine similarity
    of the nodes' weighted link profiles as distance. 1 = clusters are clearly separated."""
    nodes = [n for n in G if G.nodes[n].get("cluster") is not None]
    if len(nodes) < 3:
        return {}, float("nan")
    idx = {n: i for i, n in enumerate(nodes)}
    A = np.zeros((len(nodes), len(nodes)))
    for a, b, d in G.edges(data=True):
        if a in idx and b in idx:
            A[idx[a], idx[b]] = A[idx[b], idx[a]] = d.get(weight, 1.0)
    np.fill_diagonal(A, A.max(axis=1, initial=0) + 1e-9)  # a node is most similar to itself
    norm = np.linalg.norm(A, axis=1, keepdims=True)
    norm[norm == 0] = 1
    X = A / norm
    D = 1 - X @ X.T
    lab = np.array([G.nodes[n]["cluster"] for n in nodes])
    clusters = sorted(set(lab))
    if len(clusters) < 2:
        return {int(clusters[0]): float("nan")}, float("nan")
    s = np.zeros(len(nodes))
    for i in range(len(nodes)):
        own = lab == lab[i]
        own[i] = False
        if not own.any():
            continue
        a = D[i, own].mean()
        b = min(D[i, lab == c].mean() for c in clusters if c != lab[i])
        s[i] = (b - a) / max(a, b) if max(a, b) > 0 else 0
    per = {int(c): round(float(s[lab == c].mean()), 3) for c in clusters}
    return per, round(float(s.mean()), 3)


def modularity(G: nx.Graph, weight: str = "weight") -> float:
    groups: dict = defaultdict(set)
    for n, d in G.nodes(data=True):
        if d.get("cluster") is not None:
            groups[d["cluster"]].add(n)
    if len(groups) < 2:
        return float("nan")
    return round(nx.community.modularity(G.subgraph(set().union(*groups.values())), list(groups.values()), weight=weight), 3)


# --- cluster labels by log-likelihood ratio (Dunning 1993) --------------------------------
STOPWORDS = set("""a about above after again against all am an and any are as at be because been before being below between both but by
can could did do does doing down during each few for from further had has have having he her here hers herself him himself his how i if in
into is it its itself just me more most my myself no nor not now of off on once only or other our ours ourselves out over own same she
should so some such than that the their theirs them themselves then there these they this those through to too under until up very was we
were what when where which while who whom why will with you your yours yourself yourselves using use based via toward towards among new
study studies analysis evidence approach role effect effects impact case paper research review literature perspective framework model
models towards insights implications empirical theory theoretical toward exploring examining understanding investigating within across
how why when what does do shapes shape""".split())
_TOKEN = re.compile(r"[a-z][a-z\-]{2,}")


def _terms(text: str) -> list[str]:
    toks = [t.strip("-") for t in _TOKEN.findall(text.lower())]
    toks = [t for t in toks if t and t not in STOPWORDS]
    bigrams = [f"{a} {b}" for a, b in zip(toks, toks[1:])]
    return list(dict.fromkeys(toks + bigrams))


def llr_labels(groups: dict[int, list[str]], n_terms: int = 3, min_df: int = 2) -> dict[int, list[str]]:
    """Distinctive terms per group of texts: Dunning's log-likelihood ratio (G²) of a term's
    frequency in the group against all other groups. Bigrams are preferred over their own words."""
    df_group = {g: Counter(t for text in texts for t in set(_terms(text))) for g, texts in groups.items()}
    total = Counter()
    for c in df_group.values():
        total.update(c)
    n_docs = {g: len(texts) for g, texts in groups.items()}
    N = sum(n_docs.values())
    out = {}
    for g, cnt in df_group.items():
        n1, n2 = n_docs[g], N - n_docs[g]
        scored = []
        for t, a in cnt.items():
            if a < min_df:
                continue
            b = total[t] - a
            if a / max(n1, 1) <= b / max(n2, 1):
                continue  # only over-represented terms
            k = [a, n1 - a, b, n2 - b]
            rows, cols = [n1, n2], [a + b, N - a - b]
            g2 = 0.0
            for i, o in enumerate(k):
                e = rows[i // 2] * cols[i % 2] / N if N else 0
                if o > 0 and e > 0:
                    g2 += o * math.log(o / e)
            scored.append((2 * g2 * (1.15 if " " in t else 1.0), t))
        scored.sort(reverse=True)
        chosen: list[str] = []
        for _, t in scored:
            if any(t in c or c in t for c in chosen):
                continue
            chosen.append(t)
            if len(chosen) == n_terms:
                break
        out[g] = chosen
    return out


def cocitation_cluster_texts(corpus: Corpus, cc: nx.Graph) -> dict[int, list[str]]:
    """Titles and keywords of the documents citing each co-citation cluster (each citing document
    is assigned to the cluster it cites most), as CiteSpace does to label knowledge bases."""
    member = nx.get_node_attributes(cc, "cluster")
    groups: dict[int, list[str]] = defaultdict(list)
    for r in corpus:
        c = Counter(member[k] for k in set(r.references) if k in member)
        if c:
            groups[c.most_common(1)[0][0]].append(r.title + ". " + "; ".join(r.keywords))
    return dict(groups)


def coupling_cluster_texts(corpus: Corpus, bc: nx.Graph) -> dict[int, list[str]]:
    by_id = {r.id: r for r in corpus}
    groups: dict[int, list[str]] = defaultdict(list)
    for n, d in bc.nodes(data=True):
        if d.get("cluster") and n in by_id:
            groups[d["cluster"]].append(by_id[n].title + ". " + "; ".join(by_id[n].keywords))
    return dict(groups)


def publication_year(key: str, label: str = "") -> int | None:
    """Year a cited work was published, from its key ('PORTER M, 1990, V68, P79') or label ('Porter M (1990)')."""
    m = re.search(r"\((1[89]\d\d|20\d\d)\)", label) or re.search(r",\s*(1[89]\d\d|20\d\d)\s*,", key)
    return int(m.group(1)) if m else None
