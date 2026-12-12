"""Layout quality metrics: aspect ratio, month-to-month drift and readability."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .layouts import Leaf


def mean_aspect_ratio(leaves: Sequence[Leaf]) -> float:
    """Unweighted mean aspect ratio of the leaves."""
    return math.fsum(leaf.aspect for leaf in leaves) / len(leaves)


def weighted_aspect_ratio(leaves: Sequence[Leaf]) -> float:
    """Aspect ratio averaged with each leaf weighted by its value (equivalently its area)."""
    total = math.fsum(leaf.value for leaf in leaves)
    return math.fsum(leaf.aspect * leaf.value for leaf in leaves) / total


@dataclass(frozen=True)
class DistanceChange:
    """Layout distance change between two consecutive months."""

    mean: float
    common: int
    entries: int
    exits: int


def distance_change(previous: Sequence[Leaf], current: Sequence[Leaf]) -> DistanceChange:
    """Mean Euclidean distance of (x, y, w, h) over holdings present in both months.

    Holdings only in ``current`` are counted as entries, holdings only in ``previous`` as exits;
    neither contributes to the mean.
    """
    before = {leaf.holding: leaf for leaf in previous}
    after = {leaf.holding: leaf for leaf in current}
    common = sorted(before.keys() & after.keys())
    dists = [math.dist(before[k].rect, after[k].rect) for k in common]
    mean = math.fsum(dists) / len(dists) if dists else 0.0
    return DistanceChange(
        mean=mean,
        common=len(common),
        entries=len(after.keys() - before.keys()),
        exits=len(before.keys() - after.keys()),
    )


def readability(leaves: Sequence[Leaf]) -> float:
    """1 - direction changes / (n - 2) along the key order.

    The direction of each step is the dominant axis of the centre-to-centre vector (a tie counts
    as horizontal). Fewer than three leaves cannot change direction and score 1.
    """
    ordered = sorted(leaves, key=lambda leaf: leaf.key)
    n = len(ordered)
    if n < 3:
        return 1.0
    centres = [(leaf.x + leaf.w / 2, leaf.y + leaf.h / 2) for leaf in ordered]
    axes = []
    for (x0, y0), (x1, y1) in zip(centres, centres[1:], strict=False):
        axes.append("h" if abs(x1 - x0) >= abs(y1 - y0) else "v")
    changes = sum(1 for a, b in zip(axes, axes[1:], strict=False) if a != b)
    return 1.0 - changes / (n - 2)
