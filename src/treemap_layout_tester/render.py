"""PNG of two consecutive months under squarified beside ordered squarified."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import Normalize  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from .compare import AlgorithmLayouts  # noqa: E402
from .layouts import TreemapLayout  # noqa: E402
from .synth import Dataset  # noqa: E402

PAIR = ("squarified", "ordered_squarified")


def _draw(ax, layout: TreemapLayout, weights: dict[str, float], highlight: str, title: str) -> None:
    norm = Normalize(vmin=-0.03, vmax=0.03)
    cmap = plt.get_cmap("RdBu")
    for leaf in layout.leaves:
        active = weights.get(leaf.holding, 0.0)
        is_hot = leaf.holding == highlight
        ax.add_patch(
            Rectangle(
                (leaf.x, leaf.y),
                leaf.w,
                leaf.h,
                facecolor=cmap(norm(active)),
                edgecolor="black" if is_hot else "white",
                linewidth=2.0 if is_hot else 0.4,
                zorder=3 if is_hot else 2,
            )
        )
    for x, y, w, h in layout.sectors.values():
        ax.add_patch(
            Rectangle((x, y), w, h, fill=False, edgecolor="#333333", linewidth=1.0, zorder=4)
        )
    ax.set_xlim(0, 100)
    ax.set_ylim(100, 0)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(title, fontsize=9)


def render_png(
    dataset: Dataset,
    layouts: AlgorithmLayouts,
    month_index: int,
    out: Path,
    highlight: str | None = None,
) -> Path:
    """Draw months ``month_index`` and ``month_index + 1`` (1-based) for the two algorithms.

    Tile colour is active weight against the benchmark (blue overweight, red underweight);
    the highlighted holding has a black outline.
    """
    months = dataset.months[month_index - 1 : month_index + 1]
    if len(months) != 2:
        raise ValueError(f"month index {month_index} has no following month")
    highlight = highlight or dataset.truth["momentum"]["holding"]
    frame = dataset.frame
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 7.4), dpi=80)
    for row, month in enumerate(months):
        part = frame[frame["month"] == month]
        active = dict(zip(part["holding"], part["weight"] - part["bench_weight"], strict=True))
        for col, name in enumerate(PAIR):
            _draw(axes[row][col], layouts[name][month], active, highlight, f"{name}  {month}")
    fig.suptitle(f"Fund exposure; outlined tile is {highlight}", fontsize=10)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, format="png", metadata={"Software": None})
    plt.close(fig)
    return out
