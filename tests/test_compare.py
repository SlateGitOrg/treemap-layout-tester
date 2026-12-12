import pytest

from treemap_layout_tester.compare import (
    format_summary_table,
    format_trade_off_table,
    layout_all,
    month_metrics,
    summarise,
    trade_off,
)


def test_squarified_has_the_lowest_mean_aspect_ratio(summaries):
    best = min(summaries.values(), key=lambda s: s.mean_aspect)
    assert best.algorithm == "squarified"


def test_slice_and_dice_has_the_lowest_distance_change(summaries):
    best = min(summaries.values(), key=lambda s: s.mean_distance)
    assert best.algorithm == "slice_and_dice"


@pytest.mark.parametrize("name", ["ordered_squarified", "strip", "slice_and_dice"])
def test_ordered_layouts_halve_the_drift_of_squarified(summaries, name):
    assert summaries[name].mean_distance <= 0.5 * summaries["squarified"].mean_distance


def test_first_month_has_no_distance_change_and_later_months_count_events(dataset, layouts):
    rows = month_metrics(dataset, layouts)
    squarified = [r for r in rows if r.algorithm == "squarified"]
    assert squarified[0].distance_change is None
    assert all(r.distance_change is not None for r in squarified[1:])
    assert sum(r.entries for r in squarified) == 6
    assert sum(r.exits for r in squarified) == 8


def test_trade_off_is_relative_to_squarified(summaries):
    rows = {r.algorithm: r for r in trade_off(list(summaries.values()))}
    assert rows["squarified"].aspect_cost_pct == 0.0
    assert rows["squarified"].distance_saved_pct == 0.0
    assert all(r.aspect_cost_pct >= 0 for r in rows.values())
    assert all(r.distance_saved_pct >= 50 for n, r in rows.items() if n != "squarified")


def test_tables_list_every_algorithm(dataset, layouts):
    summaries = summarise(month_metrics(dataset, layouts))
    for text in (format_summary_table(summaries), format_trade_off_table(trade_off(summaries))):
        for name in ("squarified", "ordered_squarified", "strip", "slice_and_dice"):
            assert name in text


def test_layout_all_can_be_limited_to_some_months(dataset, layouts):
    pair = dataset.months[9:11]
    part = layout_all(dataset, pair)
    assert all(list(by_month) == pair for by_month in part.values())
    assert part["strip"][pair[0]] == layouts["strip"][pair[0]]
