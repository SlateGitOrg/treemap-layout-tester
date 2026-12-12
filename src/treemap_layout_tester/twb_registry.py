"""Field registry for FundExposure.twb: sources, calculated fields, worksheets, dashboard.

The workbook is generated from this module and validated against it, so a field renamed here
(or in a CSV header) shows up as a failed check instead of a broken Tableau view.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from .export import HOLDINGS_FILE, METRICS_FILE, POLYGON_FILE

Columns = dict[str, np.ndarray]


@dataclass(frozen=True)
class Column:
    name: str
    datatype: str  # string | real | integer
    role: str  # dimension | measure
    kind: str  # nominal | ordinal | quantitative

    @property
    def tableau_type(self) -> str:
        return self.kind


def _dim(name: str) -> Column:
    return Column(name, "string", "dimension", "nominal")


def _real(name: str) -> Column:
    return Column(name, "real", "measure", "quantitative")


def _count(name: str) -> Column:
    return Column(name, "integer", "measure", "quantitative")


@dataclass(frozen=True)
class Source:
    key: str
    caption: str
    filename: str
    columns: tuple[Column, ...]
    holding_keys: tuple[str, ...] = ()
    sector_keys: tuple[str, ...] = ()

    @property
    def column_names(self) -> list[str]:
        return [c.name for c in self.columns]


SOURCES: dict[str, Source] = {
    "polygons": Source(
        "polygons",
        "Treemap Polygons",
        POLYGON_FILE,
        (
            _dim("month"),
            _dim("algorithm"),
            _dim("sector"),
            _dim("holding"),
            Column("point_order", "integer", "dimension", "ordinal"),
            _real("x"),
            _real("y"),
            _real("weight"),
            _real("bench_weight"),
            _real("return"),
        ),
        holding_keys=("month", "algorithm", "holding"),
    ),
    "holdings": Source(
        "holdings",
        "Holdings",
        HOLDINGS_FILE,
        (
            _dim("month"),
            _dim("holding"),
            _dim("sector"),
            _real("market_value"),
            _real("weight"),
            _real("bench_weight"),
            _real("return"),
        ),
        holding_keys=("month", "holding"),
        sector_keys=("month", "sector"),
    ),
    "metrics": Source(
        "metrics",
        "Layout Metrics",
        METRICS_FILE,
        (
            _dim("month"),
            _dim("algorithm"),
            _real("mean_aspect"),
            _real("weighted_aspect"),
            _real("distance_change"),
            _count("entries"),
            _count("exits"),
            _real("readability"),
        ),
    ),
}


def _active_weight(g: Columns) -> float:
    return float(np.mean(g["weight"] - g["bench_weight"]))


def _sector_weight(g: Columns) -> float:
    return float(np.sum(g["weight"]))


def _sector_active_weight(g: Columns) -> float:
    return float(np.sum(g["weight"] - g["bench_weight"]))


def _contribution(g: Columns) -> float:
    return float(np.sum(g["weight"] * g["return"]))


@dataclass(frozen=True)
class Calc:
    """A calculated field, its Tableau formula and an independent pandas reference.

    ``levels`` maps a source key to the grains the field is checked at: ``holding`` (one mark
    per holding) and ``sector`` (one mark per sector). A field lists only the grains a worksheet
    shows it at.
    """

    name: str
    formula: str
    levels: dict[str, tuple[str, ...]]
    reference: Callable[[Columns], float] = field(compare=False)
    datatype: str = "real"

    @property
    def sources(self) -> list[str]:
        return list(self.levels)


CALCS: tuple[Calc, ...] = (
    Calc(
        "Active Weight",
        "MIN([weight]) - MIN([bench_weight])",
        {"polygons": ("holding",), "holdings": ("holding",)},
        _active_weight,
    ),
    Calc(
        "Sector Weight",
        "SUM([weight])",
        {"holdings": ("sector",)},
        _sector_weight,
    ),
    Calc(
        "Sector Active Weight",
        "SUM([weight]) - SUM([bench_weight])",
        {"holdings": ("sector",)},
        _sector_active_weight,
    ),
    Calc(
        "Contribution",
        "SUM([weight] * [return])",
        {"holdings": ("sector",)},
        _contribution,
    ),
)


@dataclass(frozen=True)
class Ref:
    """A field on a shelf: a column or calc with a derivation (none, avg, usr)."""

    field: str
    derivation: str = "none"

    def instance(self, source: Source) -> str:
        if self.derivation == "none":
            col = next((c for c in source.columns if c.name == self.field), None)
            suffix = "ok" if col and col.kind == "ordinal" else "nk"
            return f"none:{self.field}:{suffix}"
        return f"{self.derivation}:{self.field}:qk"


@dataclass(frozen=True)
class Worksheet:
    name: str
    source: str
    mark: str
    rows: tuple[Ref, ...]
    cols: tuple[Ref, ...]
    encodings: dict[str, Ref]
    filters: tuple[str, ...] = ()
    sort_by: Ref | None = None  # descending sort of the last row dimension
    reverse_rows: bool = False  # flip the vertical axis (layouts use y down, Tableau y up)


WORKSHEETS: tuple[Worksheet, ...] = (
    Worksheet(
        "Treemap",
        "polygons",
        "Polygon",
        rows=(Ref("y", "avg"),),
        cols=(Ref("x", "avg"),),
        encodings={
            "color": Ref("Active Weight", "usr"),
            "path": Ref("point_order"),
            "lod": Ref("holding"),
            "tooltip": Ref("sector"),
        },
        filters=("month", "algorithm"),
        reverse_rows=True,
    ),
    Worksheet(
        "Algorithm Comparison",
        "metrics",
        "Circle",
        rows=(Ref("distance_change", "avg"),),
        cols=(Ref("mean_aspect", "avg"),),
        encodings={"color": Ref("algorithm"), "lod": Ref("algorithm"), "text": Ref("algorithm")},
    ),
    Worksheet(
        "Sector Contribution",
        "holdings",
        "Bar",
        rows=(Ref("sector"),),
        cols=(
            Ref("Contribution", "usr"),
            Ref("Sector Weight", "usr"),
            Ref("Sector Active Weight", "usr"),
        ),
        encodings={},
        filters=("month",),
        sort_by=Ref("Contribution", "usr"),
    ),
)

DASHBOARD_NAME = "Fund Exposure"
# worksheet -> (x, y, w, h) in Tableau's 100000-unit dashboard grid
DASHBOARD_ZONES: dict[str, tuple[int, int, int, int]] = {
    "Treemap": (0, 0, 62000, 100000),
    "Algorithm Comparison": (62000, 0, 38000, 45000),
    "Sector Contribution": (62000, 45000, 38000, 55000),
}

CALC_BY_NAME = {c.name: c for c in CALCS}


def calcs_for(source_key: str) -> list[Calc]:
    return [c for c in CALCS if source_key in c.levels]


def field_names(source_key: str) -> set[str]:
    return set(SOURCES[source_key].column_names) | {c.name for c in calcs_for(source_key)}
