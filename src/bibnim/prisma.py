"""PRISMA 2020 flow diagram (databases and registers) drawn with matplotlib."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

LINE = 0.3  # height of one text line in data units
PAD = 0.18
GAP = 0.45


def _lines(d: dict[str, int], indent: str = "   ") -> list[str]:
    return [f"{indent}{k} (n = {v})" for k, v in d.items()]


def _height(lines: list[str]) -> float:
    return len(lines) * LINE + 2 * PAD


def _box(ax, x, top, w, lines, h=None):
    h = h or _height(lines)
    ax.add_patch(Rectangle((x, top - h), w, h, linewidth=1, edgecolor="#333333", facecolor="white"))
    ax.text(x + 0.15, top - PAD, "\n".join(lines), ha="left", va="top", fontsize=9, linespacing=1.35)
    return top - h


def _arrow(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color="#333333", lw=1))


def plot_prisma(c: dict, path: str | Path | None = None, title: str | None = None):
    """Draw the PRISMA 2020 diagram from Review.prisma_counts(). Saves to `path` if given (.png/.pdf/.svg)."""
    lx, rx, w = 1.0, 5.9, 4.3
    ident = ["Records identified from:", f"   Databases (n = {sum(c['databases'].values())})", *_lines(c["databases"], "      ")]
    if c["registers"]:
        ident += [f"   Registers (n = {sum(c['registers'].values())})", *_lines(c["registers"], "      ")]
    removed = ["Records removed before screening:", f"   Duplicate records (n = {c['duplicates_removed']})"]
    if c["removed_other"]:
        removed += [f"   Other reasons (n = {sum(c['removed_other'].values())})", *_lines(c["removed_other"], "      ")]
    screen_excl = ["Records excluded", f"(n = {c['screen_excluded']})"]
    if c.get("screen_pending"):
        screen_excl.append(f"Awaiting screening (n = {c['screen_pending']})")
    ft_excl = [f"Reports excluded (n = {sum(c['fulltext_excluded'].values())}):", *_lines(c["fulltext_excluded"])]
    rows = [
        (ident, removed),
        (["Records screened", f"(n = {c['screened']})"], screen_excl),
        (["Reports sought for retrieval", f"(n = {c['sought']})"], ["Reports not retrieved", f"(n = {c['not_retrieved']})"]),
        (["Reports assessed for eligibility", f"(n = {c['assessed']})"], ft_excl),
        (["Studies included in review", f"(n = {c['included']})"], None),
    ]
    heights = [max(_height(a), _height(b) if b else 0) for a, b in rows]
    total = sum(heights) + GAP * (len(rows) - 1) + 0.9
    fig, ax = plt.subplots(figsize=(10.5, total * 0.95 + 0.5))
    ax.set_xlim(0, 10.4)
    ax.set_ylim(-0.1, total)
    ax.axis("off")

    top = total - 0.1
    ax.add_patch(Rectangle((lx, top - 0.45), rx + w - lx, 0.45, facecolor="#fdd49e", edgecolor="#333333", linewidth=1))
    ax.text((lx + rx + w) / 2, top - 0.225, title or "Identification of studies via databases and registers",
            ha="center", va="center", fontsize=10, weight="bold")
    top -= 0.45 + 0.35

    row_tops, prev_bottom = [], None
    for (left, right), h in zip(rows, heights):
        row_tops.append(top)
        bottom = _box(ax, lx, top, w, left, h)
        if prev_bottom is not None:
            _arrow(ax, lx + w / 2, prev_bottom, lx + w / 2, top)
        if right:
            _box(ax, rx, top, w, right, h)
            ymid = top - h / 2
            _arrow(ax, lx + w, ymid, rx, ymid)
        prev_bottom = bottom
        top -= h + GAP

    # phase bands
    bands = [("Identification", row_tops[0], row_tops[0] - heights[0]),
             ("Screening", row_tops[1], row_tops[3] - heights[3]),
             ("Included", row_tops[4], row_tops[4] - heights[4])]
    for label, t, b in bands:
        ax.add_patch(FancyBboxPatch((0.15, b), 0.5, t - b, boxstyle="round,pad=0,rounding_size=0.12",
                                    linewidth=0, facecolor="#9ecae1"))
        ax.text(0.4, (t + b) / 2, label, rotation=90, ha="center", va="center", fontsize=10, weight="bold")

    if path:
        fig.savefig(path, dpi=200, bbox_inches="tight")
    return fig
