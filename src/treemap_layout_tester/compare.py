"""Layouts for every month and algorithm, their metrics and the stability/aspect trade-off."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .layouts import ALGORITHMS, TreemapLayout, layout_hierarchy
from .metrics import distance_change, mean_aspect_ratio, readability, weighted_aspect_ratio
from .synth import Dataset

AlgorithmLayouts = dict[str, dict[str, TreemapLayout]]


def layout_all(dataset: Dataset, months: Sequence[str] | None = None) -> AlgorithmLayouts:
    """Layout of every month (or of ``months`` only) under every algorithm.

    The result is indexed ``result[algorithm][month]``.
    """
    chosen = dataset.months if months is None else months
    return {
        name: {m: layout_hierarchy(dataset.holdings_in(m), name) for m in chosen}
        for name in ALGORITHMS
    }


@dataclass(frozen=True)
class MonthMetrics:
    month: str
    algorithm: str
    mean_aspect: float
    weighted_aspect: float
    distance_change: float | None  # None for the first month
    entries: int
    exits: int
    readability: float


def month_metrics(dataset: Dataset, layouts: AlgorithmLayouts) -> list[MonthMetrics]:
    rows: list[MonthMetrics] = []
    months = dataset.months
    for name in ALGORITHMS:
        previous = None
        for month in months:
            current = layouts[name][month]
            dist = distance_change(previous.leaves, current.leaves) if previous else None
            rows.append(
                MonthMetrics(
                    month=month,
                    algorithm=name,
                    mean_aspect=mean_aspect_ratio(current.leaves),
                    weighted_aspect=weighted_aspect_ratio(current.leaves),
                    distance_change=dist.mean if dist else None,
                    entries=dist.entries if dist else 0,
                    exits=dist.exits if dist else 0,
                    readability=readability(current.leaves),
                )
            )
            previous = current
    return rows


@dataclass(frozen=True)
class AlgorithmSummary:
    algorithm: str
    mean_aspect: float
    weighted_aspect: float
    mean_distance: float
    readability: float


def summarise(rows: list[MonthMetrics]) -> list[AlgorithmSummary]:
    """Average each metric over the months, one summary per algorithm."""
    out = []
    for name in ALGORITHMS:
        mine = [r for r in rows if r.algorithm == name]
        dists = [r.distance_change for r in mine if r.distance_change is not None]
        out.append(
            AlgorithmSummary(
                algorithm=name,
                mean_aspect=math.fsum(r.mean_aspect for r in mine) / len(mine),
                weighted_aspect=math.fsum(r.weighted_aspect for r in mine) / len(mine),
                mean_distance=math.fsum(dists) / len(dists),
                readability=math.fsum(r.readability for r in mine) / len(mine),
            )
        )
    return out


@dataclass(frozen=True)
class TradeOff:
    algorithm: str
    mean_aspect: float
    aspect_cost_pct: float  # extra mean aspect ratio against squarified
    mean_distance: float
    distance_saved_pct: float  # drift removed against squarified


def trade_off(summaries: list[AlgorithmSummary]) -> list[TradeOff]:
    """Stability against aspect-ratio table, relative to squarified."""
    ref = next(s for s in summaries if s.algorithm == "squarified")
    return [
        TradeOff(
            algorithm=s.algorithm,
            mean_aspect=s.mean_aspect,
            aspect_cost_pct=100.0 * (s.mean_aspect / ref.mean_aspect - 1.0),
            mean_distance=s.mean_distance,
            distance_saved_pct=100.0 * (1.0 - s.mean_distance / ref.mean_distance),
        )
        for s in summaries
    ]


def format_summary_table(summaries: list[AlgorithmSummary]) -> str:
    head = f"{'algorithm':<20}{'mean AR':>9}{'wtd AR':>9}{'mean dist':>11}{'readability':>13}"
    lines = [head]
    for s in summaries:
        lines.append(
            f"{s.algorithm:<20}{s.mean_aspect:>9.3f}{s.weighted_aspect:>9.3f}"
            f"{s.mean_distance:>11.3f}{s.readability:>13.3f}"
        )
    return "\n".join(lines)


def format_trade_off_table(rows: list[TradeOff]) -> str:
    head = f"{'algorithm':<20}{'mean AR':>9}{'AR cost %':>11}{'mean dist':>11}{'drift saved %':>15}"
    lines = [head]
    for r in rows:
        lines.append(
            f"{r.algorithm:<20}{r.mean_aspect:>9.3f}{r.aspect_cost_pct:>11.1f}"
            f"{r.mean_distance:>11.3f}{r.distance_saved_pct:>15.1f}"
        )
    return "\n".join(lines)
