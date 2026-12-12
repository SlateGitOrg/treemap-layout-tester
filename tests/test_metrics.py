import pytest

from treemap_layout_tester.layouts import Leaf
from treemap_layout_tester.metrics import (
    distance_change,
    mean_aspect_ratio,
    readability,
    weighted_aspect_ratio,
)


def leaf(holding, x, y, w=10.0, h=10.0, value=1.0, sector="S1"):
    return Leaf(sector, holding, value, x, y, w, h)


def test_mean_and_weighted_aspect_ratio():
    leaves = [leaf("A", 0, 0, 4, 2, value=1), leaf("B", 4, 0, 1, 1, value=3)]
    assert mean_aspect_ratio(leaves) == pytest.approx(1.5)
    assert weighted_aspect_ratio(leaves) == pytest.approx((2 * 1 + 1 * 3) / 4)


def test_readability_is_one_for_a_single_row_in_key_order():
    leaves = [leaf(h, x, 0) for h, x in zip("ABCD", (0, 10, 20, 30), strict=True)]
    assert readability(leaves) == 1.0


def test_readability_is_zero_for_right_then_down():
    leaves = [leaf("A", 0, 0), leaf("B", 10, 0), leaf("C", 10, 10)]
    assert readability(leaves) == 0.0


def test_readability_uses_key_order_not_input_order():
    leaves = [leaf("C", 20, 0), leaf("A", 0, 0), leaf("B", 10, 0)]
    assert readability(leaves) == 1.0


def test_readability_of_short_sequences_is_one():
    assert readability([leaf("A", 0, 0), leaf("B", 10, 0)]) == 1.0


def test_distance_change_counts_entries_and_exits_separately():
    before = [leaf("A", 0, 0), leaf("B", 10, 0), leaf("X", 20, 0)]
    after = [leaf("A", 3, 4), leaf("B", 10, 0), leaf("N", 30, 0)]
    result = distance_change(before, after)
    assert result.common == 2
    assert (result.entries, result.exits) == (1, 1)
    assert result.mean == pytest.approx((5.0 + 0.0) / 2)


def test_distance_change_uses_all_four_coordinates():
    before = [leaf("A", 0, 0, 10, 10)]
    after = [leaf("A", 0, 0, 13, 14)]
    assert distance_change(before, after).mean == pytest.approx(5.0)


def test_distance_change_without_common_holdings_is_zero():
    result = distance_change([leaf("A", 0, 0)], [leaf("B", 0, 0)])
    assert (result.mean, result.common, result.entries, result.exits) == (0.0, 0, 1, 1)
