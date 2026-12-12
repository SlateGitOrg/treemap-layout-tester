import pandas as pd
import pytest

from treemap_layout_tester.evaluator import (
    FormulaError,
    evaluate,
    parse,
    referenced_fields,
)

ROWS = pd.DataFrame({"a": [1.0, 2.0, 3.0], "b": [4.0, 4.0, 8.0]})


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("SUM([a])", 6.0),
        ("MIN([a]) - MIN([b])", -3.0),
        ("SUM([a] * [b])", 4 + 8 + 24),
        ("SUM([a]) / SUM([b]) * 2", 6 / 16 * 2),
        ("MAX([b]) - (MIN([a]) + 1)", 6.0),
        ("-SUM([a]) + 10", 4.0),
        ("AVG([b])", 16 / 3),
        ("SUM([a] + 1)", 9.0),
    ],
)
def test_evaluates_aggregates_and_arithmetic(formula, expected):
    assert evaluate(formula, ROWS) == pytest.approx(expected)


def test_function_names_are_case_insensitive():
    assert evaluate("sum([a])", ROWS) == 6.0


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("[a] + 1", "outside an aggregate"),
        ("SUM([zzz])", "unknown field"),
        ("SUM(MIN([a]))", "nested"),
        ("MEDIAN([a])", "unsupported function"),
        ("SUM([a]", "expected"),
        ("SUM([a]) +", "unexpected end"),
        ("SUM([a]) / 0", "division by zero"),
        ("SUM([a]) $", "unexpected"),
    ],
)
def test_rejects_malformed_or_unsound_formulas(formula, message):
    with pytest.raises(FormulaError, match=message):
        evaluate(formula, ROWS)


def test_referenced_fields_in_order_without_repeats():
    assert referenced_fields("SUM([weight] * [return]) - SUM([weight])") == ["weight", "return"]


def test_parse_respects_precedence():
    assert evaluate("SUM([a]) + SUM([a]) * 2", ROWS) == 18.0
    assert parse("SUM([a])") is not None
