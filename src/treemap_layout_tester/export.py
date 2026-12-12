"""Committed CSVs for the Tableau workbook: polygons, holdings and layout metrics."""

from __future__ import annotations

import csv
from pathlib import Path

from .compare import AlgorithmLayouts, MonthMetrics, layout_all, month_metrics
from .layouts import ALGORITHMS, Leaf
from .synth import Dataset, write_holdings_csv

POLYGON_FILE = "treemap_polygons.csv"
HOLDINGS_FILE = "holdings.csv"
METRICS_FILE = "layout_metrics.csv"

POLYGON_COLUMNS = [
    "month",
    "algorithm",
    "sector",
    "holding",
    "point_order",
    "x",
    "y",
    "weight",
    "bench_weight",
    "return",
]
METRIC_COLUMNS = [
    "month",
    "algorithm",
    "mean_aspect",
    "weighted_aspect",
    "distance_change",
    "entries",
    "exits",
    "readability",
]

# Four algorithms x four vertices x ~115 holdings makes 1.8k rows a month; the committed polygon
# file covers this window of months (1-based, inclusive) so the whole data folder stays small.
# It contains the whole momentum run (months 8-14) with context either side.
POLYGON_FIRST_MONTH = 6
POLYGON_LAST_MONTH = 15


def vertices(leaf: Leaf) -> list[tuple[float, float]]:
    """Corners top-left, top-right, bottom-right, bottom-left in layout coordinates (y down).

    That is clockwise when drawn with y pointing down (screen coordinates). The Tableau
    treemap sheet reverses its y axis so the view matches; the shoelace sum is positive here
    and negative in a y-up plot.
    """
    x, y, w, h = leaf.rect
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def polygon_rows(dataset: Dataset, layouts: AlgorithmLayouts) -> list[list[str]]:
    """One row per polygon vertex for the exported month window."""
    months = dataset.months[POLYGON_FIRST_MONTH - 1 : POLYGON_LAST_MONTH]
    attrs = {
        (r.month, r.holding): (r.weight, r.bench_weight, r.return_)
        for r in dataset.frame.rename(columns={"return": "return_"}).itertuples()
    }
    rows: list[list[str]] = []
    for month in months:
        for name in ALGORITHMS:
            for leaf in sorted(layouts[name][month].leaves, key=lambda lf: lf.key):
                weight, bench, ret = attrs[(month, leaf.holding)]
                for order, (px, py) in enumerate(vertices(leaf), start=1):
                    rows.append(
                        [
                            month,
                            name,
                            leaf.sector,
                            leaf.holding,
                            str(order),
                            f"{px:.2f}",
                            f"{py:.2f}",
                            f"{weight:.5f}",
                            f"{bench:.5f}",
                            f"{ret:.4f}",
                        ]
                    )
    return rows


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def metric_rows(rows: list[MonthMetrics]) -> list[list[str]]:
    out = []
    for r in rows:
        out.append(
            [
                r.month,
                r.algorithm,
                f"{r.mean_aspect:.4f}",
                f"{r.weighted_aspect:.4f}",
                "" if r.distance_change is None else f"{r.distance_change:.4f}",
                str(r.entries),
                str(r.exits),
                f"{r.readability:.4f}",
            ]
        )
    return out


def export_csvs(dataset: Dataset, out_dir: Path) -> dict[str, Path]:
    """Write the three CSVs into ``out_dir`` and return their paths."""
    layouts = layout_all(dataset)
    paths = {
        "polygons": out_dir / POLYGON_FILE,
        "holdings": out_dir / HOLDINGS_FILE,
        "metrics": out_dir / METRICS_FILE,
    }
    _write_csv(paths["polygons"], POLYGON_COLUMNS, polygon_rows(dataset, layouts))
    write_holdings_csv(dataset.frame, paths["holdings"])
    _write_csv(paths["metrics"], METRIC_COLUMNS, metric_rows(month_metrics(dataset, layouts)))
    return paths
