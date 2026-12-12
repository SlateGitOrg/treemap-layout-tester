import csv
from pathlib import Path

import pytest

from treemap_layout_tester.export import (
    HOLDINGS_FILE,
    METRICS_FILE,
    POLYGON_FILE,
    POLYGON_FIRST_MONTH,
    POLYGON_LAST_MONTH,
    export_csvs,
)
from treemap_layout_tester.synth import generate

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tableau" / "data"


@pytest.fixture(scope="module")
def exported(tmp_path_factory, dataset):
    out = tmp_path_factory.mktemp("export")
    export_csvs(dataset, out)
    return out


def read(path):
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_every_leaf_has_four_clockwise_vertices_with_the_right_area(exported, layouts):
    rows = read(exported / POLYGON_FILE)
    polys = {}
    for r in rows:
        polys.setdefault((r["month"], r["algorithm"], r["holding"]), []).append(r)
    true_rects = {
        (month, name, leaf.holding): leaf.rect
        for name, by_month in layouts.items()
        for month, layout in by_month.items()
        for leaf in layout.leaves
    }
    assert polys
    for key, pts in polys.items():
        assert [p["point_order"] for p in pts] == ["1", "2", "3", "4"]
        xy = [(float(p["x"]), float(p["y"])) for p in pts]
        signed = sum(
            x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(xy, xy[1:] + xy[:1], strict=True)
        )
        assert signed > 0  # clockwise on screen, where y points down
        _x, _y, w, h = true_rects[key]
        # Coordinates are written to 2 dp (each off by at most 0.005), so a side can be off by
        # 0.01 and the area by at most 0.01 * (w + h) + 0.01 ** 2.
        assert abs(signed) / 2 == pytest.approx(w * h, abs=0.01 * (w + h) + 1e-4)
        assert xy[0] == (pytest.approx(_x, abs=0.005 + 1e-9), pytest.approx(_y, abs=0.005 + 1e-9))


def test_exits_and_entries_appear_only_while_in_the_fund(exported, dataset):
    rows = read(exported / POLYGON_FILE)
    months = dataset.months
    window = months[POLYGON_FIRST_MONTH - 1 : POLYGON_LAST_MONTH]
    seen = {}
    for r in rows:
        seen.setdefault(r["holding"], set()).add(r["month"])
    for e in dataset.truth["exits"]:
        if e["holding"] in seen:
            assert all(m < months[e["first_absent_month"] - 1] for m in seen[e["holding"]])
    for e in dataset.truth["entries"]:
        if e["holding"] in seen:
            assert all(m >= months[e["first_month"] - 1] for m in seen[e["holding"]])
    exits_in_window = [
        e
        for e in dataset.truth["exits"]
        if window[0] < months[e["first_absent_month"] - 1] <= window[-1]
    ]
    assert exits_in_window, "the window should contain an exit to make this test meaningful"
    for e in exits_in_window:
        assert months[e["first_absent_month"] - 1] not in seen[e["holding"]]
        assert months[e["first_absent_month"] - 2] in seen[e["holding"]]


def test_polygon_attributes_match_the_holdings_table(exported):
    holdings = {(r["month"], r["holding"]): r for r in read(exported / HOLDINGS_FILE)}
    for r in read(exported / POLYGON_FILE)[:400]:
        h = holdings[(r["month"], r["holding"])]
        assert r["weight"] == h["weight"] and r["bench_weight"] == h["bench_weight"]
        assert r["return"] == h["return"] and r["sector"] == h["sector"]


def test_metrics_csv_has_one_row_per_month_and_algorithm(exported):
    rows = read(exported / METRICS_FILE)
    assert len(rows) == 24 * 4
    first = [r for r in rows if r["month"] == "2024-01"]
    assert all(r["distance_change"] == "" for r in first)


def test_same_seed_gives_byte_identical_polygon_csvs(tmp_path, exported):
    export_csvs(generate(7), tmp_path)
    assert (tmp_path / POLYGON_FILE).read_bytes() == (exported / POLYGON_FILE).read_bytes()
    assert (tmp_path / METRICS_FILE).read_bytes() == (exported / METRICS_FILE).read_bytes()


def test_committed_data_stays_under_the_size_budget():
    files = [DATA / POLYGON_FILE, DATA / HOLDINGS_FILE, DATA / METRICS_FILE]
    assert sum(f.stat().st_size for f in files) < 1_500_000


def test_committed_polygons_cover_the_window_with_four_algorithms():
    rows = read(DATA / POLYGON_FILE)
    assert {r["algorithm"] for r in rows} == {
        "squarified",
        "ordered_squarified",
        "strip",
        "slice_and_dice",
    }
    assert len({r["month"] for r in rows}) == POLYGON_LAST_MONTH - POLYGON_FIRST_MONTH + 1
