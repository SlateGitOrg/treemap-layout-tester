"""Static and numeric validation of FundExposure.twb against the exported CSVs."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .evaluator import FormulaError, evaluate_tree, parse, referenced_fields
from .twb_registry import (
    CALCS,
    DASHBOARD_NAME,
    SOURCES,
    WORKSHEETS,
    Calc,
    Source,
)

TOLERANCE = 1e-9
_SHELF_REF = re.compile(r"\[([^\]]+)\]\.\[([a-z]+):(.+):([a-z]+)\]")


@dataclass
class Report:
    """Problems found plus a line per check that ran."""

    problems: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _csv_header(path: Path) -> list[str]:
    with path.open(encoding="utf-8") as fh:
        return fh.readline().rstrip("\n").split(",")


def _check_sources(root: ET.Element, data_dir: Path, report: Report) -> dict[str, list[str]]:
    """Datasource set, file names, and relation columns against the CSV headers."""
    headers: dict[str, list[str]] = {}
    found = {ds.get("name"): ds for ds in root.findall("./datasources/datasource")}
    for key in SOURCES.keys() - found.keys():
        report.problems.append(f"datasource {key!r} is missing from the workbook")
    for key in found.keys() - SOURCES.keys():
        report.problems.append(f"workbook has unknown datasource {key!r}")
    for key, source in SOURCES.items():
        ds = found.get(key)
        csv_path = data_dir / source.filename
        if not csv_path.exists():
            report.problems.append(f"{source.filename}: file not found in {data_dir}")
            continue
        header = _csv_header(csv_path)
        headers[key] = header
        if ds is None:
            continue
        conn = ds.find(".//named-connection/connection")
        if conn is None or conn.get("filename") != source.filename:
            report.problems.append(f"datasource {key!r} does not point at {source.filename}")
        twb_cols = [c.get("name") for c in ds.findall("./connection/relation/columns/column")]
        for name in twb_cols:
            if name not in header:
                report.problems.append(
                    f"{source.filename}: workbook column {name!r} is not in the CSV header"
                )
        for name in header:
            if name not in twb_cols:
                report.problems.append(
                    f"{source.filename}: CSV column {name!r} is not declared in the workbook"
                )
        for name in source.column_names:
            if name not in header:
                report.problems.append(f"{source.filename}: registry column {name!r} is missing")
        report.checks.append(f"{source.filename}: {len(header)} columns match the workbook")
    return headers


def _check_calcs(root: ET.Element, headers: dict[str, list[str]], report: Report) -> None:
    for key in SOURCES:
        ds = next(
            (d for d in root.findall("./datasources/datasource") if d.get("name") == key), None
        )
        if ds is None:
            continue
        found = {}
        for col in ds.findall("./column"):
            calc = col.find("calculation")
            if calc is not None:
                found[col.get("caption")] = calc.get("formula")
        expected = {c.name: c.formula for c in CALCS if key in c.levels}
        for name in expected.keys() - found.keys():
            report.problems.append(f"{key}: calculated field {name!r} is missing")
        for name in found.keys() - expected.keys():
            report.problems.append(f"{key}: unexpected calculated field {name!r}")
        for name, formula in expected.items():
            if name not in found:
                continue
            if found[name] != formula:
                report.problems.append(
                    f"{key}: {name!r} formula is {found[name]!r}, registry has {formula!r}"
                )
            available = set(headers.get(key, SOURCES[key].column_names)) | set(expected)
            for ref in referenced_fields(found[name]):
                if ref not in available:
                    report.problems.append(
                        f"{key}: {name!r} references [{ref}], which is not a column of "
                        f"{SOURCES[key].filename}"
                    )
            report.checks.append(f"{key}: calculated field {name!r} references resolve")


def _check_shelf_ref(text: str, sheet: str, report: Report) -> None:
    m = _SHELF_REF.fullmatch(text)
    if not m:
        report.problems.append(f"worksheet {sheet!r}: cannot read shelf reference {text!r}")
        return
    key, _prefix, name, _suffix = m.groups()
    if key not in SOURCES:
        report.problems.append(f"worksheet {sheet!r}: unknown datasource {key!r}")
    elif name not in SOURCES[key].column_names and name not in {
        c.name for c in CALCS if key in c.levels
    }:
        report.problems.append(f"worksheet {sheet!r}: field {name!r} does not exist in {key!r}")


def _check_worksheets(root: ET.Element, report: Report) -> None:
    sheets = {w.get("name"): w for w in root.findall("./worksheets/worksheet")}
    expected = {w.name: w for w in WORKSHEETS}
    for name in expected.keys() - sheets.keys():
        report.problems.append(f"worksheet {name!r} is missing")
    for name in sheets.keys() - expected.keys():
        report.problems.append(f"unexpected worksheet {name!r}")
    for name, spec in expected.items():
        el = sheets.get(name)
        if el is None:
            continue
        mark = el.find("./table/panes/pane/mark")
        if mark is None or mark.get("class") != spec.mark:
            report.problems.append(f"worksheet {name!r}: mark is not {spec.mark}")
        refs: list[str] = []
        for tag in ("rows", "cols"):
            text = el.findtext(f"./table/{tag}") or ""
            refs += re.findall(r"\[[^\]]+\]\.\[[^\]]+\]", text)
        for enc in el.findall("./table/panes/pane/encodings/*"):
            refs.append(enc.get("column", ""))
        for flt in el.findall("./table/view/filter"):
            refs.append(flt.get("column", ""))
        for ref in refs:
            if ref.count("[") == 2 and ":" in ref:
                _check_shelf_ref(ref, name, report)
            else:
                m = re.fullmatch(r"\[([^\]]+)\]\.\[([^\]]+)\]", ref)
                if not m or m.group(2) not in {
                    *SOURCES[spec.source].column_names,
                    *(c.name for c in CALCS),
                }:
                    report.problems.append(f"worksheet {name!r}: bad filter reference {ref!r}")
        reversed_axis = [
            e
            for e in el.findall("./table/style/style-rule[@element='axis']/encoding")
            if e.get("reverse") == "true" and e.get("scope") == "rows"
        ]
        if spec.reverse_rows and not reversed_axis:
            report.problems.append(
                f"worksheet {name!r}: the vertical axis is not reversed, so y-down layouts "
                "would plot upside down"
            )
        used = {r.field for r in [*spec.rows, *spec.cols, *spec.encodings.values()]}
        for field_name in sorted(used):
            if field_name not in {*SOURCES[spec.source].column_names, *(c.name for c in CALCS)}:
                report.problems.append(
                    f"worksheet {name!r}: field {field_name!r} is not in the registry"
                )
        report.checks.append(f"worksheet {name!r}: {len(refs)} field references resolve")


def _check_dashboard(root: ET.Element, report: Report) -> None:
    dash = next((d for d in root.findall("./dashboards/dashboard")), None)
    if dash is None or dash.get("name") != DASHBOARD_NAME:
        report.problems.append(f"dashboard {DASHBOARD_NAME!r} is missing")
        return
    placed = {z.get("name") for z in dash.iter("zone") if z.get("name")}
    sheet_names = {w.name for w in WORKSHEETS}
    for name in sheet_names - placed:
        report.problems.append(f"dashboard does not place worksheet {name!r}")
    for name in placed - sheet_names:
        report.problems.append(f"dashboard zone {name!r} is not a worksheet")
    report.checks.append(
        f"dashboard {DASHBOARD_NAME!r} places {len(placed & sheet_names)} worksheets"
    )


def _recompute(calc: Calc, source: Source, frame: pd.DataFrame, level: str, report: Report) -> None:
    keys = list(source.holding_keys if level == "holding" else source.sector_keys)
    tree = parse(calc.formula)
    columns = {c: frame[c].to_numpy() for c in frame.columns}
    groups = 0
    for key, idx in sorted(frame.groupby(keys, sort=False).indices.items()):
        group = {name: values[idx] for name, values in columns.items()}
        try:
            got = evaluate_tree(tree, group)
        except FormulaError as exc:
            report.problems.append(f"{source.key}: {calc.name!r} cannot be evaluated: {exc}")
            return
        want = calc.reference(group)
        if not math.isclose(got, want, rel_tol=TOLERANCE, abs_tol=TOLERANCE):
            report.problems.append(
                f"{source.key}: {calc.name!r} at {level} level is {got!r}, Python gives {want!r}"
                f" for {dict(zip(keys, key, strict=True))}"
            )
            return
        groups += 1
    report.checks.append(f"{source.key}: {calc.name!r} matches Python on {groups} {level} marks")


def _check_values(data_dir: Path, headers: dict[str, list[str]], report: Report) -> None:
    for calc in CALCS:
        for key, levels in calc.levels.items():
            source = SOURCES[key]
            path = data_dir / source.filename
            header = headers.get(key)
            if header is None:
                continue
            needed = set(referenced_fields(calc.formula)) | set(source.holding_keys)
            if not needed <= set(header):
                continue  # already reported as a missing column
            frame = pd.read_csv(path, dtype={"month": str})
            for level in levels:
                _recompute(calc, source, frame, level, report)


def validate_twb(twb_path: Path, data_dir: Path | None = None) -> Report:
    """Run the static checks, then recompute every calculated field and compare with Python."""
    report = Report()
    data_dir = data_dir or twb_path.parent / "data"
    try:
        root = ET.parse(twb_path).getroot()
    except (ET.ParseError, OSError) as exc:
        report.problems.append(f"cannot read {twb_path.name}: {exc}")
        return report
    report.checks.append(f"{twb_path.name} is well-formed XML")
    headers = _check_sources(root, data_dir, report)
    _check_calcs(root, headers, report)
    _check_worksheets(root, report)
    _check_dashboard(root, report)
    _check_values(data_dir, headers, report)
    return report
