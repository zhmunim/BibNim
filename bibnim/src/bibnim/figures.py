"""Publication-quality static figures: science maps and the fronts-to-knowledge-base flow.

Network maps use a ForceAtlas2 layout, clusters coloured in a colourblind-checked order,
labels placed without overlaps, and a legend that names each cluster. Every figure is saved
as PNG (300 dpi) and SVG (for journals and further editing).
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects  # noqa: E402,F401
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

from .plots import GRID, INK, INK2, OTHER, PALETTE  # noqa: E402

RAMP = LinearSegmentedColormap.from_list("bibnim_blue", ["#DCE7F2", "#8FB3D9", "#2F6FAE", "#173B63"])


def cluster_color(c) -> str:
    return PALETTE[c - 1] if isinstance(c, int) and 1 <= c <= len(PALETTE) else OTHER


def layout(G: nx.Graph, weight: str = "weight", seed: int = 42) -> dict:
    """ForceAtlas2 (networkx >= 3.4), falling back to a spring layout."""
    if G.number_of_nodes() == 0:
        return {}
    try:
        return nx.forceatlas2_layout(G, max_iter=400, weight=weight, seed=seed, scaling_ratio=3.0, gravity=1.0,
                                     dissuade_hubs=False, linlog=False)
    except (AttributeError, TypeError):
        return nx.spring_layout(G, weight=weight, seed=seed, iterations=200, k=1.5 / math.sqrt(max(1, G.number_of_nodes())))


def top_subgraph(G: nx.Graph, size_attr: str, max_nodes: int = 120) -> nx.Graph:
    """Keep the `max_nodes` largest nodes and drop those left without links."""
    if G.number_of_nodes() <= max_nodes:
        H = G.copy()
    else:
        keep = sorted(G, key=lambda n: G.nodes[n].get(size_attr, G.degree(n)) or 0, reverse=True)[:max_nodes]
        H = G.subgraph(keep).copy()
    H.remove_nodes_from([n for n in list(H) if H.degree(n) == 0])
    return H


def _place_labels(ax, fig, pos, labels, sizes, max_labels):
    """Greedy, collision-free labels: biggest nodes first, skip any label that would overlap."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    placed = []
    order = sorted(labels, key=lambda n: sizes[n], reverse=True)
    shown = 0
    for n in order:
        if shown >= max_labels:
            break
        fs = 7 + 5 * math.sqrt(sizes[n] / max(sizes.values()))
        r_pt = math.sqrt(sizes[n]) / 2 + 2  # marker radius in points
        spots = ((0, 0, "center", "center"), (0, -r_pt, "center", "top"), (0, r_pt, "center", "bottom"),
                 (r_pt, 0, "left", "center"), (-r_pt, 0, "right", "center"))  # on, below, above, right, left
        for dx, dy, ha, va in spots:
            t = ax.annotate(labels[n], pos[n], xytext=(dx, dy), textcoords="offset points", fontsize=fs,
                            ha=ha, va=va, color=INK, zorder=5, annotation_clip=False)
            bb = t.get_window_extent(renderer=renderer).expanded(1.06, 1.2)
            if not any(bb.overlaps(p) for p in placed):
                t.set_path_effects([matplotlib.patheffects.withStroke(linewidth=2.6, foreground="white")])
                placed.append(bb)
                shown += 1
                break
            t.remove()


def network_map(
    G: nx.Graph, path: str | Path | None = None, title: str = "", size_attr: str = "occurrences",
    label_attr: str = "label", color_by: str = "cluster", cluster_names: dict | None = None,
    max_nodes: int = 120, max_labels: int = 45, weight: str = "weight", subtitle: str = "",
):
    """Draw a science map. color_by='cluster', or a numeric node attribute such as 'year'."""
    import matplotlib.patheffects  # noqa: F401  (used by _place_labels)

    H = top_subgraph(G, size_attr, max_nodes)
    fig, ax = plt.subplots(figsize=(11, 9))
    ax.set_axis_off()
    if H.number_of_nodes() == 0:
        ax.text(0.5, 0.5, "No links at these thresholds", ha="center", transform=ax.transAxes, color=INK2)
        return _save(fig, path)
    pos = layout(H, weight=weight)
    raw = {n: (H.nodes[n].get(size_attr) or H.degree(n)) for n in H}
    mx = max(raw.values()) or 1
    sizes = {n: 25 + 900 * math.sqrt(raw[n] / mx) for n in H}
    clusters = {n: H.nodes[n].get("cluster") for n in H}

    if color_by == "cluster":
        colors = {n: cluster_color(clusters[n]) for n in H}
    else:
        vals = [H.nodes[n].get(color_by) for n in H if H.nodes[n].get(color_by) is not None]
        lo, hi = (np.percentile(vals, 5), np.percentile(vals, 95)) if vals else (0, 1)
        hi = hi if hi > lo else lo + 1
        colors = {n: (RAMP((H.nodes[n][color_by] - lo) / (hi - lo)) if H.nodes[n].get(color_by) is not None else OTHER) for n in H}

    ws = [d.get(weight, 1) for *_, d in H.edges(data=True)]
    wmax = max(ws) if ws else 1
    segs, ecol, ewid = [], [], []
    for (a, b, d) in sorted(H.edges(data=True), key=lambda e: e[2].get(weight, 1)):
        segs.append([pos[a], pos[b]])
        same = clusters[a] == clusters[b] and color_by == "cluster"
        c = matplotlib.colors.to_rgba(colors[a] if same else "#9a9a9a", alpha=0.18 if same else 0.10)
        ecol.append(c)
        ewid.append(0.3 + 2.2 * math.sqrt(d.get(weight, 1) / wmax))
    ax.add_collection(LineCollection(segs, colors=ecol, linewidths=ewid, zorder=1, capstyle="round"))
    nodes = list(H)
    ax.scatter([pos[n][0] for n in nodes], [pos[n][1] for n in nodes], s=[sizes[n] for n in nodes],
               c=[colors[n] for n in nodes], edgecolors="white", linewidths=1.2, zorder=3)
    ax.autoscale()
    ax.margins(0.06)
    labels = {n: str(H.nodes[n].get(label_attr, n))[:38] for n in H}
    _place_labels(ax, fig, pos, labels, sizes, max_labels)

    ax.text(0, 1.06, title, transform=ax.transAxes, fontsize=14, fontweight="bold", color=INK, va="bottom")
    if subtitle:
        ax.text(0, 1.025, subtitle, transform=ax.transAxes, fontsize=9.5, color=INK2, va="bottom")
    if color_by == "cluster":
        counts = Counter(c for c in clusters.values() if c)
        handles = []
        for c, n in sorted(counts.items())[: len(PALETTE)]:
            name = (cluster_names or {}).get(c, "")
            handles.append(plt.Line2D([], [], marker="o", ls="", markersize=8, color=cluster_color(c),
                                      label=f"{c}. {name} ({n})" if name else f"Cluster {c} ({n})"))
        if len(counts) > len(PALETTE):
            handles.append(plt.Line2D([], [], marker="o", ls="", markersize=8, color=OTHER, label=f"{len(counts) - len(PALETTE)} smaller clusters"))
        ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=2, frameon=False, fontsize=9,
                  handletextpad=0.4, columnspacing=1.6)
    else:
        sm = plt.cm.ScalarMappable(cmap=RAMP, norm=plt.Normalize(lo, hi))
        cb = fig.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.03, pad=0.02, aspect=30, shrink=0.45)
        cb.set_label("Mean publication year" if color_by == "year" else color_by.replace("_", " ").capitalize(), color=INK2)
        cb.outline.set_visible(False)
        if color_by == "year":
            cb.formatter = matplotlib.ticker.FormatStrFormatter("%d")
            cb.update_ticks()
    return _save(fig, path)


def _save(fig, path):
    if path:
        path = Path(path)
        fig.savefig(path.with_suffix(".png"), dpi=300, bbox_inches="tight", facecolor="white")
        fig.savefig(path.with_suffix(".svg"), bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return fig


# --- research fronts -> knowledge bases ----------------------------------------------
def fronts_to_bases(crosstab, path: str | Path | None = None, front_names: dict | None = None,
                    base_names: dict | None = None, title: str = "Which knowledge bases each research front draws on",
                    min_share: float = 0.03):
    """Alluvial diagram: research fronts (bibliographic-coupling clusters, left) connected to the
    knowledge bases (co-citation clusters, right) whose references they cite. Ribbon width =
    number of citations. Flows under `min_share` of a front's citations are left out."""
    M = crosstab.copy()
    fronts = [int(i) for i in M.index]
    bases = [int(str(c).split("_")[-1]) for c in M.columns]
    M.columns = bases
    # order the knowledge bases by the front that cites them most, to minimise crossing ribbons
    bases = sorted(bases, key=lambda b: (fronts.index(int(M[b].idxmax())), -M[b].max()))
    M = M[bases]
    total = M.values.sum()
    fig, ax = plt.subplots(figsize=(11, max(5, 0.55 * max(len(fronts), len(bases)) + 3)))
    ax.set_axis_off()
    if total == 0:
        return _save(fig, path)
    gap = 0.02 * total
    xL, xR, wbar = 0.0, 1.0, 0.035

    def stack(items, sums):
        y, out = 0.0, {}
        for k in items:
            out[k] = [y, y + sums[k]]
            y += sums[k] + gap
        return out, y - gap

    fsum = {f: float(M.loc[f].sum()) for f in fronts}
    bsum = {b: float(M[b].sum()) for b in bases}
    L, hL = stack(fronts, fsum)
    R, hR = stack(bases, bsum)
    off = (hL - hR) / 2
    for b in R:
        R[b] = [R[b][0] + off, R[b][1] + off]
    lcur = {f: L[f][0] for f in fronts}
    rcur = {b: R[b][0] for b in bases}
    for f in fronts:
        for b in bases:
            v = float(M.loc[f, b])
            if v <= 0 or v < min_share * fsum[f]:
                continue
            y0l, y1l = lcur[f], lcur[f] + v
            y0r, y1r = rcur[b], rcur[b] + v
            lcur[f], rcur[b] = y1l, y1r
            xa, xb = xL + wbar, xR - wbar
            xm = (xa + xb) / 2
            verts = [(xa, y0l), (xm, y0l), (xm, y0r), (xb, y0r), (xb, y1r), (xm, y1r), (xm, y1l), (xa, y1l), (xa, y0l)]
            codes = [MPath.MOVETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.LINETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.CLOSEPOLY]
            ax.add_patch(PathPatch(MPath(verts, codes), facecolor=cluster_color(f), alpha=0.35, edgecolor="none"))
    for f in fronts:
        ax.add_patch(plt.Rectangle((xL, L[f][0]), wbar, L[f][1] - L[f][0], color=cluster_color(f)))
        name = (front_names or {}).get(f, "")
        ax.text(xL - 0.01, sum(L[f]) / 2, f"Front {f}" + (f": {name}" if name else "") + f"  ({int(fsum[f])})",
                ha="right", va="center", fontsize=9.5, color=INK)
    for b in bases:
        ax.add_patch(plt.Rectangle((xR - wbar, R[b][0]), wbar, R[b][1] - R[b][0], color="#5c5c5c"))
        name = (base_names or {}).get(b, "")
        ax.text(xR + 0.01, sum(R[b]) / 2, f"Base {b}" + (f": {name}" if name else "") + f"  ({int(bsum[b])})",
                ha="left", va="center", fontsize=9.5, color=INK)
    ax.set_xlim(-0.75, 1.75)
    ax.set_ylim(max(hL, hR) + gap, -gap)
    ax.set_title(title, loc="left", fontsize=14, fontweight="bold", color=INK)
    ax.text(-0.75, max(hL, hR) + gap * 0.5, "Left: research fronts (bibliographic coupling clusters). Right: knowledge bases "
            "(co-citation clusters). Ribbon width = references cited.", fontsize=9, color=INK2, va="top")
    return _save(fig, path)


def fronts_to_bases_interactive(crosstab, path: str | Path, front_names: dict | None = None, base_names: dict | None = None) -> bool:
    """Interactive version (plotly Sankey). Returns False if plotly is not installed."""
    try:
        import plotly.graph_objects as go
    except ImportError:
        return False
    fronts = [int(i) for i in crosstab.index]
    bases = [int(str(c).split("_")[-1]) for c in crosstab.columns]
    labels = [f"Front {f}: {(front_names or {}).get(f, '')}" for f in fronts] + [f"Base {b}: {(base_names or {}).get(b, '')}" for b in bases]
    colors = [cluster_color(f) for f in fronts] + ["#7a7a7a"] * len(bases)
    src, tgt, val, lcol = [], [], [], []
    for i, f in enumerate(fronts):
        for j, b in enumerate(bases):
            v = int(crosstab.iloc[i, j])
            if v > 0:
                src.append(i)
                tgt.append(len(fronts) + j)
                val.append(v)
                lcol.append(matplotlib.colors.to_hex(cluster_color(f)) + "55")
    fig = go.Figure(go.Sankey(node=dict(label=labels, color=colors, pad=14, thickness=16, line=dict(width=0)),
                              link=dict(source=src, target=tgt, value=val, color=lcol)))
    fig.update_layout(title="Research fronts and the knowledge bases they draw on", font=dict(size=12), height=max(450, 40 * len(labels)),
                      margin=dict(l=10, r=10, t=50, b=10), paper_bgcolor="white")
    fig.write_html(str(path), include_plotlyjs="cdn")
    return True


def bridges_table(G: nx.Graph, label_attr: str = "label", top: int = 25):
    """Nodes that connect clusters: participation coefficient (share of links outside the own
    cluster, Guimerà & Amaral 2005) and betweenness."""
    import pandas as pd

    if G.number_of_nodes() < 3:
        return pd.DataFrame()
    cl = nx.get_node_attributes(G, "cluster")
    btw = nx.betweenness_centrality(G, k=min(400, G.number_of_nodes()), seed=42, weight=None)
    rows = []
    for n in G:
        per: dict = defaultdict(float)
        tot = 0.0
        for m, d in G[n].items():
            w = d.get("weight", 1)
            per[cl.get(m)] += w
            tot += w
        p = 1 - sum((v / tot) ** 2 for v in per.values()) if tot else 0
        rows.append({"node": n, "label": G.nodes[n].get(label_attr, n), "cluster": cl.get(n), "links": G.degree(n),
                     "participation": round(p, 3), "betweenness": round(btw.get(n, 0), 4),
                     "clusters_linked": sum(1 for c in per if c != cl.get(n))})
    df = pd.DataFrame(rows)
    df["bridge_score"] = (df["participation"] * np.log1p(df["links"])).round(3)
    return df.sort_values("bridge_score", ascending=False).head(top).reset_index(drop=True)


# --- CiteSpace-style views, in bibnim's design ---------------------------------------
def bursts_chart(df, path: str | Path | None = None, title: str = "Bursts", last_year: int | None = None):
    """One row per burst: a light line from first use, a dark bar for the burst period,
    blue when the burst is still running in the last year of the data."""
    fig_h = 1.2 + 0.32 * max(1, len(df))
    fig, ax = plt.subplots(figsize=(10, fig_h))
    if df is None or df.empty:
        ax.set_axis_off()
        ax.text(0.5, 0.5, "No bursts detected", ha="center", transform=ax.transAxes, color=INK2)
        return _save(fig, path)
    last = last_year or int(df["end"].max())
    rows = df.sort_values(["begin", "strength"], ascending=[True, False]).reset_index(drop=True)
    y0 = int(rows["first"].min())
    for i, r in rows.iterrows():
        y = len(rows) - 1 - i
        ax.plot([r["first"], last + 1], [y, y], color=GRID, lw=2.2, solid_capstyle="butt", zorder=1)
        ongoing = int(r["end"]) == last
        ax.barh(y, r["end"] + 1 - r["begin"], left=r["begin"], height=0.42, color=PALETTE[0] if ongoing else INK, zorder=2)
        ax.text(last + 1.6, y, f"{r['strength']:.1f}", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([str(lab)[:42] for lab in rows["label"][::-1]], fontsize=9.5, color=INK)
    ax.set_xlim(y0 - 0.5, last + 3.2)
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.xaxis.get_major_locator().set_params(integer=True)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK)
    ax.text(0, -0.9 / fig_h, f"Dark bar: burst period. Blue: still bursting in {last}. Number: burst strength (Kleinberg).",
            transform=ax.transAxes, fontsize=8.5, color=INK2)
    return _save(fig, path)


def strata_chart(corpus, cc: nx.Graph, path: str | Path | None = None, labels: dict | None = None, ref_bursts=None,
                 max_nodes: int = 140, title: str = "Where the field comes from: intellectual traditions over time"):
    """Timeline of co-citation clusters (after CiteSpace's timeline view): one lane per tradition,
    cited works at their publication year, sized by citations; bursting works outlined, works
    with betweenness >= 0.1 double-ringed."""
    from .temporal import publication_year

    keep = sorted(cc, key=lambda n: cc.nodes[n].get("citations", 0), reverse=True)[:max_nodes]
    btw = nx.betweenness_centrality(cc, normalized=True) if cc.number_of_nodes() > 2 else {}
    burst = set(ref_bursts["item"]) if ref_bursts is not None and len(ref_bursts) else set()
    nodes = []
    for n in keep:
        y = publication_year(n, cc.nodes[n].get("label", ""))
        if y and cc.nodes[n].get("cluster"):
            nodes.append((n, y, cc.nodes[n]["cluster"], cc.nodes[n].get("citations", 1)))
    if not nodes:
        fig, ax = plt.subplots(figsize=(8, 2))
        ax.set_axis_off()
        return _save(fig, path)
    lanes = defaultdict(list)
    for t in nodes:
        lanes[t[2]].append(t)
    order = sorted(lanes, key=lambda c: np.mean([t[1] for t in lanes[c]]))
    lane_in = 0.95
    fig, ax = plt.subplots(figsize=(12, 1.1 + lane_in * len(order)))
    mx = max(t[3] for t in nodes)
    xs = [t[1] for t in nodes]
    x0, x1 = min(xs) - 1, max(xs) + 1
    width_pt, lane_pt = 12 * 72 * 0.78, lane_in * 72  # approximate plot width and lane height in points
    to_pt = lambda yr: (yr - x0) / (x1 - x0) * width_pt  # noqa: E731
    pos = {}
    for li, c in enumerate(order):
        yc = len(order) - 1 - li
        ax.axhspan(yc - 0.5, yc + 0.5, color="#ECEFE8" if li % 2 == 0 else "white", zorder=0)
        placed = []  # (x_pt, offset_pt, radius_pt)
        for n, y, _, g in sorted(lanes[c], key=lambda t: -t[3]):
            size = 18 + 260 * g / mx
            r = math.sqrt(size) / 2 + 0.8
            xp, off, k = to_pt(y), 0.0, 0
            while any(math.hypot(px - xp, po - off) < pr + r for px, po, pr in placed) and k < 40:
                k += 1
                off = (1 if k % 2 else -1) * math.ceil(k / 2) * 2.5
            off = max(-lane_pt * 0.42, min(lane_pt * 0.42, off))
            placed.append((xp, off, r))
            yy = yc + off / lane_pt
            pos[n] = (y, yy)
            if btw.get(n, 0) >= 0.1:
                ax.scatter(y, yy, s=size * 2.3, facecolors="none", edgecolors=INK, linewidths=1.0, zorder=3)
            ax.scatter(y, yy, s=size, color=INK if n in burst else "#7E8B93", edgecolors="white", linewidths=0.7, zorder=4)
        taken = []
        for n, y, _, g in sorted(lanes[c], key=lambda t: -t[3])[:6]:
            if len(taken) >= 3 or any(abs(y - ty) < (x1 - x0) * 0.09 for ty in taken):
                continue
            taken.append(y)
            ax.annotate(cc.nodes[n].get("label", n), pos[n], xytext=(6, 0), textcoords="offset points", fontsize=8,
                        va="center", color=INK, zorder=5,
                        path_effects=[matplotlib.patheffects.withStroke(linewidth=2.2, foreground="white")])
    for a, b, d in cc.edges(data=True):
        if a in pos and b in pos:
            (ax1, ay1), (ax2, ay2) = pos[a], pos[b]
            xm, ym = (ax1 + ax2) / 2, min(max(ay1, ay2) + 0.08 + 0.02 * abs(ax2 - ax1) ** 0.5, len(order) - 0.55)
            ax.add_patch(PathPatch(MPath([(ax1, ay1), (xm, ym), (ax2, ay2)], [MPath.MOVETO, MPath.CURVE3, MPath.CURVE3]),
                                   fill=False, edgecolor=INK, alpha=0.035, lw=0.6, zorder=2))
    names = {}
    try:
        from .temporal import cocitation_cluster_texts, llr_labels
        names = {c: ", ".join(t[:2]) for c, t in llr_labels(cocitation_cluster_texts(corpus, cc)).items()}
    except Exception:  # noqa: BLE001
        pass
    ax.set_yticks(range(len(order)))
    import textwrap
    ax.set_yticklabels(["\n".join(textwrap.wrap(f"{chr(65 + i)}  {names.get(c, '')}", 26)[:2]) for i, c in reversed(list(enumerate(order)))],
                       fontsize=9.5, color=INK)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.5, len(order) - 0.5)
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.xaxis.get_major_locator().set_params(integer=True)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK)
    ax.set_xlim(x0, x1)
    ax.set_xlabel("Publication year of the cited work. Dark: citation burst. Ring: betweenness centrality ≥ 0.1 (links traditions).", color=INK2, fontsize=9)
    return _save(fig, path)
