"""Four treemap algorithms for a two-level hierarchy on a square canvas.

Coordinates have their origin at the top left and y grows downwards. A rectangle is
``(x, y, w, h)``. The three row-based helpers take values in the order they should be laid
out; ``layout_hierarchy`` decides that order (by value for ``squarified``, by a stable key for
the ordered algorithms).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

Rect = tuple[float, float, float, float]

CANVAS = 100.0


def aspect(w: float, h: float) -> float:
    """Aspect ratio of a rectangle, always >= 1."""
    short, long_ = (w, h) if w <= h else (h, w)
    return long_ / short if short > 0 else math.inf


def _areas(values: Sequence[float], rect: Rect) -> list[float]:
    total = math.fsum(values)
    area = rect[2] * rect[3]
    return [v / total * area for v in values]


def _worst(row: Sequence[float], side: float) -> float:
    """Worst aspect ratio of a row of areas laid along a side of the given length."""
    s = math.fsum(row)
    return max(side * side * max(row) / (s * s), s * s / (side * side * min(row)))


def squarify(values: Sequence[float], rect: Rect) -> list[Rect]:
    """Squarified treemap (Bruls, Huizing and van Wijk 2000) for values in the given order.

    Rows are laid along the shorter side of the remaining rectangle. A value joins the current
    row while the row's worst aspect ratio does not increase.
    """
    if not values:
        return []
    areas = _areas(values, rect)
    x, y, w, h = rect
    out: list[Rect] = []
    i = 0
    n = len(areas)
    while i < n:
        side = min(w, h)
        end = i + 1
        worst = _worst(areas[i:end], side)
        while end < n:
            candidate = _worst(areas[i : end + 1], side)
            if candidate > worst:
                break
            worst = candidate
            end += 1
        row = areas[i:end]
        s = math.fsum(row)
        if w >= h:  # a column on the left edge, as wide as the row needs
            col_w = s / h
            cy = y
            for a in row:
                cell_h = a / col_w
                out.append((x, cy, col_w, cell_h))
                cy += cell_h
            x += col_w
            w -= col_w
        else:  # a row along the top edge
            row_h = s / w
            cx = x
            for a in row:
                cell_w = a / row_h
                out.append((cx, y, cell_w, row_h))
                cx += cell_w
            y += row_h
            h -= row_h
        i = end
    return out


def strip(values: Sequence[float], rect: Rect) -> list[Rect]:
    """Strip treemap (Bederson, Shneiderman and Wattenberg 2002) for values in the given order.

    Horizontal strips are filled in order. A new strip starts when adding the next value would
    raise the current strip's mean aspect ratio.
    """
    if not values:
        return []
    areas = _areas(values, rect)
    x, y, w, h = rect
    out: list[Rect] = []
    i = 0
    n = len(areas)

    def strip_aspects(group: Sequence[float], remaining: float, height: float) -> list[float]:
        strip_h = math.fsum(group) / remaining * height
        return [aspect(a / strip_h, strip_h) for a in group]

    while i < n:
        remaining = math.fsum(areas[i:])
        end = i + 1
        current = _mean(strip_aspects(areas[i:end], remaining, h))
        while end < n:
            candidate = _mean(strip_aspects(areas[i : end + 1], remaining, h))
            if candidate > current:
                break
            current = candidate
            end += 1
        group = areas[i:end]
        strip_h = math.fsum(group) / remaining * h
        cx = x
        for a in group:
            cell_w = a / strip_h
            out.append((cx, y, cell_w, strip_h))
            cx += cell_w
        y += strip_h
        h -= strip_h
        i = end
    return out


def slice_and_dice(values: Sequence[float], rect: Rect, depth: int = 0) -> list[Rect]:
    """Slice-and-dice: split along x at even depths and along y at odd depths, in order."""
    if not values:
        return []
    total = math.fsum(values)
    x, y, w, h = rect
    out: list[Rect] = []
    for v in values:
        share = v / total
        if depth % 2 == 0:
            out.append((x, y, w * share, h))
            x += w * share
        else:
            out.append((x, y, w, h * share))
            y += h * share
    return out


def _mean(xs: Sequence[float]) -> float:
    return math.fsum(xs) / len(xs)


@dataclass(frozen=True)
class Holding:
    """One position in one month."""

    id: str
    sector: str
    value: float


@dataclass(frozen=True)
class Leaf:
    """A laid-out holding."""

    sector: str
    holding: str
    value: float
    x: float
    y: float
    w: float
    h: float

    @property
    def rect(self) -> Rect:
        return (self.x, self.y, self.w, self.h)

    @property
    def key(self) -> tuple[str, str]:
        return (self.sector, self.holding)

    @property
    def aspect(self) -> float:
        return aspect(self.w, self.h)


@dataclass(frozen=True)
class TreemapLayout:
    """Leaves in layout order plus the rectangle of each sector."""

    algorithm: str
    leaves: tuple[Leaf, ...]
    sectors: dict[str, Rect]

    def by_holding(self) -> dict[str, Leaf]:
        return {leaf.holding: leaf for leaf in self.leaves}

    def in_key_order(self) -> list[Leaf]:
        return sorted(self.leaves, key=lambda leaf: leaf.key)


def _slice_rects(values: Sequence[float], rect: Rect, depth: int) -> list[Rect]:
    return slice_and_dice(values, rect, depth)


@dataclass(frozen=True)
class _Algorithm:
    sorted_by_value: bool
    place: Callable[[Sequence[float], Rect, int], list[Rect]]


ALGORITHMS: dict[str, _Algorithm] = {
    "squarified": _Algorithm(True, lambda v, r, d: squarify(v, r)),
    "ordered_squarified": _Algorithm(False, lambda v, r, d: squarify(v, r)),
    "strip": _Algorithm(False, lambda v, r, d: strip(v, r)),
    "slice_and_dice": _Algorithm(False, _slice_rects),
}


def layout_hierarchy(
    holdings: Sequence[Holding], algorithm: str, canvas: float = CANVAS
) -> TreemapLayout:
    """Lay out sectors, then the holdings inside each sector, on a square canvas.

    Zero-value holdings are dropped. ``squarified`` orders both levels by value descending with
    ties broken by id; the other algorithms order by the stable key (sector, holding id), so a
    new holding takes its key position and values never change the order.
    """
    try:
        alg = ALGORITHMS[algorithm]
    except KeyError:
        raise ValueError(
            f"unknown algorithm {algorithm!r}; choose from {', '.join(ALGORITHMS)}"
        ) from None
    live = [h for h in holdings if h.value > 0]
    if not live:
        return TreemapLayout(algorithm, (), {})
    groups: dict[str, list[Holding]] = {}
    for h in live:
        groups.setdefault(h.sector, []).append(h)
    totals = {s: math.fsum(h.value for h in hs) for s, hs in groups.items()}
    if alg.sorted_by_value:
        sector_order = sorted(groups, key=lambda s: (-totals[s], s))
    else:
        sector_order = sorted(groups)
    root: Rect = (0.0, 0.0, canvas, canvas)
    sector_rects = dict(
        zip(sector_order, alg.place([totals[s] for s in sector_order], root, 0), strict=True)
    )
    leaves: list[Leaf] = []
    for s in sector_order:
        if alg.sorted_by_value:
            children = sorted(groups[s], key=lambda h: (-h.value, h.id))
        else:
            children = sorted(groups[s], key=lambda h: h.id)
        rects = alg.place([c.value for c in children], sector_rects[s], 1)
        for child, (x, y, w, h) in zip(children, rects, strict=True):
            leaves.append(Leaf(s, child.id, child.value, x, y, w, h))
    return TreemapLayout(algorithm, tuple(leaves), sector_rects)
