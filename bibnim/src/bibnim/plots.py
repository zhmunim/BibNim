"""Static figures (matplotlib) with a colorblind-checked categorical palette."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import pandas as pd  # noqa: E402

# Categorical order validated for colour-vision deficiency on adjacent pairs; slot 9+ -> grey.
PALETTE = ["#2F6FAE", "#C8902E", "#3E8E5A", "#7A4E9C", "#B5523B", "#1F9AB5", "#C9688E", "#7D8A2E"]
OTHER = "#AEB5B0"
INK, INK2, GRID = "#1C2733", "#56616B", "#E2E6E0"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.titleweight": "bold", "axes.titlesize": 12,
    "axes.titlelocation": "left", "figure.dpi": 100, "savefig.dpi": 200, "savefig.bbox": "tight",
})


def _save(fig, path):
    if path:
        fig.savefig(path)
        plt.close(fig)
    return fig


def cluster_color(c: int | None) -> str:
    return PALETTE[(c - 1)] if c and 1 <= c <= len(PALETTE) else OTHER


def annual_production(df: pd.DataFrame, path: str | Path | None = None, title="Documents per year"):
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.bar(df["year"], df["documents"], color=PALETTE[0], width=0.8)
    ax.set_title(title)
    ax.set_ylabel("Documents")
    ax.grid(axis="x", visible=False)
    ax.xaxis.get_major_locator().set_params(integer=True)
    return _save(fig, path)


def top_bar(df: pd.DataFrame, label: str, value: str, path: str | Path | None = None, title: str = "", n: int = 15):
    d = df.head(n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 0.32 * len(d) + 1.2))
    ax.barh(d[label].astype(str).str.slice(0, 60), d[value], color=PALETTE[0], height=0.7)
    for y, v in enumerate(d[value]):
        ax.text(v, y, f" {v:g}", va="center", fontsize=8, color=INK2)
    ax.set_title(title)
    ax.set_xlabel(value.replace("_", " ").capitalize())
    ax.grid(axis="y", visible=False)
    return _save(fig, path)


def network(G: nx.Graph, path: str | Path | None = None, title: str = "", max_labels: int = 30,
            size_attr: str | None = None, seed: int = 42):
    """Draw a clustered network; node size by `size_attr` (or degree); labels on the biggest nodes."""
    fig, ax = plt.subplots(figsize=(10, 8))
    ax.axis("off")
    ax.set_title(title)
    if G.number_of_nodes() == 0:
        ax.text(0.5, 0.5, "No nodes above threshold", ha="center", transform=ax.transAxes)
        return _save(fig, path)
    pos = nx.spring_layout(G, weight="weight", seed=seed, k=1.5 / max(1, G.number_of_nodes()) ** 0.5)
    sizes = {n: (G.nodes[n].get(size_attr) if size_attr else None) or G.degree(n) for n in G}
    mx = max(sizes.values()) or 1
    clusters = nx.get_node_attributes(G, "cluster")
    nx.draw_networkx_edges(G, pos, ax=ax, alpha=0.15, width=0.6, edge_color=INK2)
    nx.draw_networkx_nodes(G, pos, ax=ax, node_size=[30 + 600 * sizes[n] / mx for n in G],
                           node_color=[cluster_color(clusters.get(n)) for n in G],
                           edgecolors="white", linewidths=1.5)
    top = sorted(G, key=lambda n: sizes[n], reverse=True)[:max_labels]
    nx.draw_networkx_labels(G, pos, ax=ax, labels={n: str(G.nodes[n].get("label", n))[:40] for n in top},
                            font_size=7, font_color=INK)
    shown = sorted({c for c in clusters.values()})
    if shown:
        handles = [plt.Line2D([], [], marker="o", ls="", color=cluster_color(c), label=f"Cluster {c}")
                   for c in shown[: len(PALETTE)]]
        if len(shown) > len(PALETTE):
            handles.append(plt.Line2D([], [], marker="o", ls="", color=OTHER, label="Other clusters"))
        ax.legend(handles=handles, loc="lower left", frameon=False, fontsize=8)
    return _save(fig, path)


def thematic_map(df: pd.DataFrame, path: str | Path | None = None, title: str = "Thematic map"):
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.set_title(title)
    if df.empty:
        return _save(fig, path)
    mc, md = df["centrality"].median(), df["density"].median()
    ax.axvline(mc, color=INK2, lw=1, ls="--")
    ax.axhline(md, color=INK2, lw=1, ls="--")
    mx = df["occurrences"].max()
    for i, r in df.reset_index(drop=True).iterrows():
        ax.scatter(r["centrality"], r["density"], s=200 + 2500 * r["occurrences"] / mx,
                   color=PALETTE[i % len(PALETTE)] if i < len(PALETTE) else OTHER, alpha=0.75,
                   edgecolors="white", linewidths=2)
        ax.annotate(r["label"].replace("; ", "\n"), (r["centrality"], r["density"]), ha="center", va="center", fontsize=7)
    for (x, y, t, ha, va) in [(0.99, 0.99, "Motor themes", "right", "top"), (0.01, 0.99, "Niche themes", "left", "top"),
                              (0.01, 0.01, "Emerging or\ndeclining themes", "left", "bottom"),
                              (0.99, 0.01, "Basic themes", "right", "bottom")]:
        ax.text(x, y, t, transform=ax.transAxes, ha=ha, va=va, color=INK2, fontsize=9, style="italic")
    ax.set_xlabel("Centrality (relevance to the field)")
    ax.set_ylabel("Density (development of the theme)")
    return _save(fig, path)


def database_overlap(df: pd.DataFrame, path: str | Path | None = None, title: str = "Records by database combination"):
    return top_bar(df, "databases", "records", path, title, n=len(df))
