"""A small evaluator for the Tableau calculated fields used by the workbook.

Supports ``MIN``, ``MAX``, ``SUM`` and ``AVG`` over row-level expressions, the arithmetic
operators ``+ - * /``, parentheses, unary minus, numbers and ``[field]`` references. A bare
field outside an aggregate is an error, as it is in Tableau.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

AGGREGATES = {"MIN", "MAX", "SUM", "AVG"}
_TOKEN = re.compile(r"\s*(?:(\d+\.?\d*)|\[([^\]]+)\]|([A-Za-z_]+)|(.))")
FIELD_REF = re.compile(r"\[([^\]]+)\]")


class FormulaError(ValueError):
    """The formula cannot be parsed or evaluated."""


@dataclass(frozen=True)
class Num:
    value: float


@dataclass(frozen=True)
class Field:
    name: str


@dataclass(frozen=True)
class Neg:
    operand: object


@dataclass(frozen=True)
class BinOp:
    op: str
    left: object
    right: object


@dataclass(frozen=True)
class Agg:
    func: str
    arg: object


def referenced_fields(formula: str) -> list[str]:
    """Field names in ``[brackets]``, in order of first appearance."""
    seen: list[str] = []
    for name in FIELD_REF.findall(formula):
        if name not in seen:
            seen.append(name)
    return seen


def _tokens(formula: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    pos = 0
    text = formula.rstrip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise FormulaError(f"cannot tokenise {formula!r} at {pos}")
        pos = m.end()
        num, field, word, sym = m.groups()
        if num is not None:
            out.append(("num", num))
        elif field is not None:
            out.append(("field", field))
        elif word is not None:
            out.append(("word", word.upper()))
        else:
            out.append(("sym", sym))
    return out


class _Parser:
    def __init__(self, formula: str) -> None:
        self.formula = formula
        self.tokens = _tokens(formula)
        self.pos = 0

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self) -> tuple[str, str]:
        tok = self.peek()
        if tok is None:
            raise FormulaError(f"unexpected end of {self.formula!r}")
        self.pos += 1
        return tok

    def expect(self, symbol: str) -> None:
        if self.take() != ("sym", symbol):
            raise FormulaError(f"expected {symbol!r} in {self.formula!r}")

    def parse(self) -> object:
        node = self.expr()
        leftover = self.peek()
        if leftover is not None:
            raise FormulaError(f"unexpected {leftover[1]!r} in {self.formula!r}")
        return node

    def expr(self) -> object:
        node = self.term()
        while (tok := self.peek()) and tok[0] == "sym" and tok[1] in "+-":
            self.take()
            node = BinOp(tok[1], node, self.term())
        return node

    def term(self) -> object:
        node = self.factor()
        while (tok := self.peek()) and tok[0] == "sym" and tok[1] in "*/":
            self.take()
            node = BinOp(tok[1], node, self.factor())
        return node

    def factor(self) -> object:
        kind, text = self.take()
        if kind == "num":
            return Num(float(text))
        if kind == "field":
            return Field(text)
        if kind == "word":
            if text not in AGGREGATES:
                raise FormulaError(f"unsupported function {text} in {self.formula!r}")
            self.expect("(")
            arg = self.expr()
            self.expect(")")
            return Agg(text, arg)
        if text == "(":
            node = self.expr()
            self.expect(")")
            return node
        if text == "-":
            return Neg(self.factor())
        raise FormulaError(f"unexpected {text!r} in {self.formula!r}")


def parse(formula: str) -> object:
    """Parse a formula into an expression tree."""
    return _Parser(formula).parse()


Columns = dict[str, np.ndarray]


def _columns(rows: pd.DataFrame | Columns) -> Columns:
    if isinstance(rows, pd.DataFrame):
        return {c: rows[c].to_numpy() for c in rows.columns}
    return rows


def _eval(node: object, rows: Columns, in_agg: bool) -> float | np.ndarray:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Field):
        if not in_agg:
            raise FormulaError(f"[{node.name}] used outside an aggregate")
        if node.name not in rows:
            raise FormulaError(f"unknown field [{node.name}]")
        return rows[node.name].astype(float)
    if isinstance(node, Neg):
        return -_eval(node.operand, rows, in_agg)
    if isinstance(node, BinOp):
        left = _eval(node.left, rows, in_agg)
        right = _eval(node.right, rows, in_agg)
        if node.op == "+":
            return left + right
        if node.op == "-":
            return left - right
        if node.op == "*":
            return left * right
        if not isinstance(right, np.ndarray) and right == 0:
            raise FormulaError("division by zero")
        return left / right
    if isinstance(node, Agg):
        if in_agg:
            raise FormulaError("nested aggregates")
        inner = _eval(node.arg, rows, True)
        values = np.asarray(inner, dtype=float)
        if values.ndim == 0:
            values = np.full(len(next(iter(rows.values()))), float(values))
        funcs = {"MIN": np.min, "MAX": np.max, "SUM": np.sum, "AVG": np.mean}
        return float(funcs[node.func](values))
    raise FormulaError(f"cannot evaluate {node!r}")


def evaluate(formula: str, rows: pd.DataFrame | Columns) -> float:
    """Evaluate ``formula`` over the rows of one group (one mark in Tableau terms)."""
    return evaluate_tree(parse(formula), rows)


def evaluate_tree(tree: object, rows: pd.DataFrame | Columns) -> float:
    result = _eval(tree, _columns(rows), False)
    if isinstance(result, np.ndarray):
        raise FormulaError("formula does not aggregate its fields")
    return float(result)
