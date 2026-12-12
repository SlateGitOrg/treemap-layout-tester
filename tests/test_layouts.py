import pytest

from treemap_layout_tester.layouts import (
    Holding,
    aspect,
    layout_hierarchy,
    slice_and_dice,
    squarify,
    strip,
)


def assert_rects(got, want, tol=1e-4):
    assert len(got) == len(want)
    for g, w in zip(got, want, strict=True):
        assert g == pytest.approx(w, abs=tol)


def test_squarified_hand_traced_example():
    rects = squarify([6, 6, 4, 3, 2, 2, 1], (0, 0, 6, 4))
    assert_rects(
        rects,
        [
            (0, 0, 3, 2),
            (0, 2, 3, 2),
            (3, 0, 1.7143, 2.3333),
            (4.7143, 0, 1.2857, 2.3333),
            (3, 2.3333, 1.2, 1.6667),
            (4.2, 2.3333, 1.2, 1.6667),
            (5.4, 2.3333, 0.6, 1.6667),
        ],
    )
    mean = sum(aspect(w, h) for _, _, w, h in rects) / len(rects)
    assert mean == pytest.approx(1.6759, abs=1e-4)


def test_strip_hand_traced_example():
    rects = strip([2, 2, 2, 2], (0, 0, 4, 2))
    assert_rects(
        rects,
        [(0, 0, 1.3333, 1.5), (1.3333, 0, 1.3333, 1.5), (2.6667, 0, 1.3333, 1.5), (0, 1.5, 4, 0.5)],
    )


def test_strip_closes_a_strip_when_the_mean_aspect_ratio_would_rise():
    # Values 6, 6, 2, 2, 1, 1 in a 6 x 4 rectangle (areas 8, 8, 2.6667, 2.6667, 1.3333, 1.3333).
    # Strip 1: one tile has aspect 4.5; two tiles (3 x 2.6667 each) have mean 1.125; a third would
    # make the strip 3.1111 high with aspects 1.21, 1.21 and 3.63, mean 2.02 > 1.125, so the
    # strip closes after two tiles. Strip 2 (6 x 1.3333): the mean falls from 13.5 to 3.375, 1.8
    # and 1.4167 as tiles join, so all four stay together with widths 2, 2, 1, 1.
    rects = strip([6, 6, 2, 2, 1, 1], (0, 0, 6, 4))
    assert_rects(
        rects,
        [
            (0, 0, 3, 2.6667),
            (3, 0, 3, 2.6667),
            (0, 2.6667, 2, 1.3333),
            (2, 2.6667, 2, 1.3333),
            (4, 2.6667, 1, 1.3333),
            (5, 2.6667, 1, 1.3333),
        ],
    )


def test_slice_and_dice_alternates_direction_by_depth():
    assert_rects(slice_and_dice([1, 3], (0, 0, 4, 2), depth=0), [(0, 0, 1, 2), (1, 0, 3, 2)])
    assert_rects(slice_and_dice([1, 3], (0, 0, 4, 2), depth=1), [(0, 0, 4, 0.5), (0, 0.5, 4, 1.5)])


def test_empty_inputs_give_no_rectangles():
    assert squarify([], (0, 0, 1, 1)) == []
    assert strip([], (0, 0, 1, 1)) == []
    assert slice_and_dice([], (0, 0, 1, 1)) == []


def test_aspect_is_symmetric_and_at_least_one():
    assert aspect(4, 1) == aspect(1, 4) == 4
    assert aspect(3, 3) == 1


def _holdings():
    return [
        Holding("H1", "S2", 10),
        Holding("H2", "S1", 1),
        Holding("H3", "S1", 5),
        Holding("H4", "S2", 30),
        Holding("H5", "S1", 0),  # zero value: dropped
    ]


def test_zero_value_holdings_are_dropped():
    lay = layout_hierarchy(_holdings(), "squarified")
    assert sorted(lf.holding for lf in lay.leaves) == ["H1", "H2", "H3", "H4"]


def test_squarified_orders_by_value_with_id_tie_break():
    hs = [Holding("B", "S1", 5), Holding("A", "S1", 5), Holding("C", "S1", 9)]
    lay = layout_hierarchy(hs, "squarified")
    assert [lf.holding for lf in lay.leaves] == ["C", "A", "B"]


def test_ordered_algorithms_use_key_order_not_value_order():
    for name in ("ordered_squarified", "strip", "slice_and_dice"):
        lay = layout_hierarchy(_holdings(), name)
        assert [lf.key for lf in lay.leaves] == [
            ("S1", "H2"),
            ("S1", "H3"),
            ("S2", "H1"),
            ("S2", "H4"),
        ]


def test_entering_holding_takes_its_key_position():
    before = [Holding("H1", "S1", 4), Holding("H3", "S1", 4), Holding("H5", "S1", 4)]
    after = [*before, Holding("H2", "S1", 4)]
    lay = layout_hierarchy(after, "ordered_squarified")
    assert [lf.holding for lf in lay.leaves] == ["H1", "H2", "H3", "H5"]


def test_slice_and_dice_hierarchy_cuts_sectors_along_x_and_holdings_along_y():
    lay = layout_hierarchy(
        [Holding("A", "S1", 1), Holding("B", "S2", 1), Holding("C", "S2", 1)], "slice_and_dice"
    )
    assert lay.sectors["S1"] == pytest.approx((0, 0, 100 / 3, 100))
    leaves = lay.by_holding()
    assert leaves["B"].rect == pytest.approx((100 / 3, 0, 200 / 3, 50))
    assert leaves["C"].rect == pytest.approx((100 / 3, 50, 200 / 3, 50))


def test_unknown_algorithm_is_rejected():
    with pytest.raises(ValueError, match="unknown algorithm"):
        layout_hierarchy(_holdings(), "treemap")


def test_empty_hierarchy_has_no_leaves():
    assert layout_hierarchy([Holding("A", "S1", 0)], "strip").leaves == ()
