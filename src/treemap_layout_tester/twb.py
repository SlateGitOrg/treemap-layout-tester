"""Generate tableau/FundExposure.twb from the field registry."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from .twb_registry import (
    DASHBOARD_NAME,
    DASHBOARD_ZONES,
    SOURCES,
    WORKSHEETS,
    Calc,
    Column,
    Ref,
    Source,
    Worksheet,
    calcs_for,
)

VERSION = "18.1"
WORKBOOK_NAME = "FundExposure.twb"

_DERIVATION = {"none": "None", "avg": "Avg", "usr": "User"}
_LOCAL_TYPE = {"string": "string", "real": "real", "integer": "integer"}
_AGG = {"string": "Count", "real": "Sum", "integer": "Sum"}


def _sub(parent: ET.Element, tag: str, **attrs: str) -> ET.Element:
    return ET.SubElement(parent, tag, {k: v for k, v in attrs.items()})


def _column_el(parent: ET.Element, col: Column) -> None:
    _sub(
        parent,
        "column",
        datatype=col.datatype,
        name=f"[{col.name}]",
        role=col.role,
        type=col.kind,
    )


def _calc_el(parent: ET.Element, calc: Calc) -> None:
    el = _sub(
        parent,
        "column",
        caption=calc.name,
        datatype=calc.datatype,
        name=f"[{calc.name}]",
        role="measure",
        type="quantitative",
    )
    _sub(el, "calculation", **{"class": "tableau", "formula": calc.formula})


def _datasource(root: ET.Element, source: Source) -> None:
    ds = _sub(root, "datasource", caption=source.caption, inline="true", name=source.key)
    ds.set("version", VERSION)
    conn = _sub(ds, "connection", **{"class": "federated"})
    named = _sub(conn, "named-connections")
    nc = _sub(named, "named-connection", caption="data", name=f"textscan.{source.key}")
    _sub(
        nc,
        "connection",
        **{
            "class": "textscan",
            "directory": "data",
            "filename": source.filename,
            "password": "",
            "server": "",
        },
    )
    rel = _sub(
        conn,
        "relation",
        connection=f"textscan.{source.key}",
        name=source.filename,
        table=f"[{source.filename.replace('.', '#')}]",
        type="table",
    )
    cols = _sub(rel, "columns")
    cols.set("character-set", "UTF-8")
    cols.set("header", "yes")
    cols.set("locale", "en_US")
    cols.set("separator", ",")
    for i, col in enumerate(source.columns):
        _sub(cols, "column", datatype=col.datatype, name=col.name, ordinal=str(i))
    records = _sub(conn, "metadata-records")
    for i, col in enumerate(source.columns):
        rec = _sub(records, "metadata-record", **{"class": "column"})
        _sub(rec, "remote-name").text = col.name
        _sub(rec, "local-name").text = f"[{col.name}]"
        _sub(rec, "parent-name").text = f"[{source.filename}]"
        _sub(rec, "ordinal").text = str(i)
        _sub(rec, "local-type").text = _LOCAL_TYPE[col.datatype]
        _sub(rec, "aggregation").text = _AGG[col.datatype]
    for col in source.columns:
        _column_el(ds, col)
    for calc in calcs_for(source.key):
        _calc_el(ds, calc)


def _shelf(refs: tuple[Ref, ...], source: Source, joiner: str) -> str:
    return joiner.join(f"[{source.key}].[{r.instance(source)}]" for r in refs)


def _worksheet(root: ET.Element, sheet: Worksheet) -> None:
    source = SOURCES[sheet.source]
    ws = _sub(root, "worksheet", name=sheet.name)
    table = _sub(ws, "table")
    view = _sub(table, "view")
    ds_list = _sub(view, "datasources")
    _sub(ds_list, "datasource", caption=source.caption, name=source.key)
    deps = _sub(view, "datasource-dependencies", datasource=source.key)

    refs: list[Ref] = [*sheet.rows, *sheet.cols, *sheet.encodings.values()]
    refs += [Ref(f) for f in sheet.filters]
    used: dict[str, None] = {}
    for r in refs:
        used.setdefault(r.field)
    columns = {c.name: c for c in source.columns}
    calcs = {c.name: c for c in calcs_for(source.key)}
    for name in used:
        if name in columns:
            _column_el(deps, columns[name])
        else:
            _calc_el(deps, calcs[name])
    seen: dict[str, None] = {}
    for r in refs:
        inst = r.instance(source)
        if inst in seen:
            continue
        seen[inst] = None
        kind = columns[r.field].kind if r.field in columns else "quantitative"
        if r.derivation == "none" and r.field in columns:
            kind = columns[r.field].kind
        _sub(
            deps,
            "column-instance",
            column=f"[{r.field}]",
            derivation=_DERIVATION[r.derivation],
            name=f"[{inst}]",
            pivot="key",
            type=kind,
        )
    if sheet.sort_by is not None:
        last = sheet.rows[-1]
        _sub(
            view,
            "computed-sort",
            column=f"[{source.key}].[{last.field}]",
            direction="DESC",
            using=f"[{source.key}].[{sheet.sort_by.instance(source)}]",
        )
    for f in sheet.filters:
        flt = _sub(view, "filter", **{"class": "categorical", "column": f"[{source.key}].[{f}]"})
        _sub(flt, "groupfilter", function="level-members", level=f"[{f}]")
    slices = _sub(view, "slices")
    for f in sheet.filters:
        _sub(slices, "column").text = f"[{source.key}].[{f}]"
    _sub(view, "aggregation", value="true")
    style = _sub(table, "style")
    if sheet.reverse_rows:
        # Layouts put y = 0 at the top; Tableau's y axis points up, so flip it to match.
        rule = _sub(style, "style-rule", element="axis")
        _sub(
            rule,
            "encoding",
            attr="space",
            **{"class": "0"},
            field=f"[{source.key}].[{sheet.rows[0].instance(source)}]",
            **{"field-type": "quantitative"},
            reverse="true",
            scope="rows",
            type="space",
        )
    panes = _sub(table, "panes")
    pane = _sub(panes, "pane")
    _sub(_sub(pane, "view"), "breakdown", value="auto")
    _sub(pane, "mark", **{"class": sheet.mark})
    if sheet.encodings:
        enc = _sub(pane, "encodings")
        for channel, ref in sheet.encodings.items():
            _sub(enc, channel, column=f"[{source.key}].[{ref.instance(source)}]")
    _sub(table, "rows").text = _shelf(sheet.rows, source, " / ")
    _sub(table, "cols").text = _shelf(sheet.cols, source, " + ")


def _dashboard(root: ET.Element) -> None:
    dashboards = _sub(root, "dashboards")
    dash = _sub(dashboards, "dashboard", name=DASHBOARD_NAME)
    _sub(dash, "style")
    _sub(
        dash,
        "size",
        maxheight="900",
        maxwidth="1400",
        minheight="900",
        minwidth="1400",
    )
    zones = _sub(dash, "zones")
    outer = _sub(zones, "zone", h="100000", id="1", type="layout-basic", w="100000", x="0", y="0")
    for i, (name, (x, y, w, h)) in enumerate(DASHBOARD_ZONES.items(), start=2):
        _sub(outer, "zone", h=str(h), id=str(i), name=name, w=str(w), x=str(x), y=str(y))


def _windows(root: ET.Element) -> None:
    windows = _sub(root, "windows")
    windows.set("source-height", "30")
    for sheet in WORKSHEETS:
        win = _sub(windows, "window", **{"class": "worksheet", "name": sheet.name})
        _sub(win, "cards")
        _sub(win, "viewpoint")
    _sub(windows, "window", **{"class": "dashboard", "name": DASHBOARD_NAME})


def build_twb() -> str:
    """Return the workbook XML for the registry."""
    root = ET.Element(
        "workbook",
        {
            "original-version": VERSION,
            "version": VERSION,
            "source-platform": "win",
            "xmlns:user": "http://www.tableausoftware.com/xml/user",
        },
    )
    _sub(root, "preferences")
    sources = _sub(root, "datasources")
    for source in SOURCES.values():
        _datasource(sources, source)
    worksheets = _sub(root, "worksheets")
    for sheet in WORKSHEETS:
        _worksheet(worksheets, sheet)
    _dashboard(root)
    _windows(root)
    ET.indent(root, space="  ")
    return (
        "<?xml version='1.0' encoding='utf-8' ?>\n" + ET.tostring(root, encoding="unicode") + "\n"
    )


def write_twb(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_twb(), encoding="utf-8")
    return path
