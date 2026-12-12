import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from treemap_layout_tester.export import export_csvs
from treemap_layout_tester.twb import build_twb, write_twb
from treemap_layout_tester.twb_registry import (
    CALC_BY_NAME,
    CALCS,
    DASHBOARD_NAME,
    SOURCES,
    WORKSHEETS,
)
from treemap_layout_tester.validate import validate_twb

ROOT = Path(__file__).resolve().parents[1]
TWB = ROOT / "tableau" / "FundExposure.twb"
DATA = ROOT / "tableau" / "data"


def test_committed_workbook_validates():
    report = validate_twb(TWB)
    assert report.problems == []
    assert any("Active Weight" in c and "holding marks" in c for c in report.checks)
    assert any("Sector Weight" in c and "sector marks" in c for c in report.checks)


def test_committed_workbook_is_what_the_generator_writes():
    assert TWB.read_text(encoding="utf-8") == build_twb()


def test_calculated_fields_have_the_specified_formulas():
    assert CALC_BY_NAME["Active Weight"].formula == "MIN([weight]) - MIN([bench_weight])"
    assert CALC_BY_NAME["Sector Weight"].formula == "SUM([weight])"
    assert CALC_BY_NAME["Sector Active Weight"].formula == "SUM([weight]) - SUM([bench_weight])"
    assert CALC_BY_NAME["Contribution"].formula == "SUM([weight] * [return])"


def test_workbook_has_three_worksheets_and_one_dashboard():
    root = ET.fromstring(build_twb())
    assert [w.get("name") for w in root.findall("./worksheets/worksheet")] == [
        "Treemap",
        "Algorithm Comparison",
        "Sector Contribution",
    ]
    assert [d.get("name") for d in root.findall("./dashboards/dashboard")] == [DASHBOARD_NAME]


def test_treemap_sheet_uses_polygon_marks_with_path_detail_and_filters():
    root = ET.fromstring(build_twb())
    sheet = next(w for w in root.iter("worksheet") if w.get("name") == "Treemap")
    assert sheet.find("./table/panes/pane/mark").get("class") == "Polygon"
    enc = {e.tag: e.get("column") for e in sheet.find("./table/panes/pane/encodings")}
    assert enc["path"] == "[polygons].[none:point_order:ok]"
    assert enc["lod"] == "[polygons].[none:holding:nk]"
    filters = [f.get("column") for f in sheet.findall("./table/view/filter")]
    assert filters == ["[polygons].[month]", "[polygons].[algorithm]"]


def test_registry_and_worksheets_only_use_known_fields():
    for sheet in WORKSHEETS:
        known = set(SOURCES[sheet.source].column_names) | {
            c.name for c in CALCS if sheet.source in c.levels
        }
        refs = [*sheet.rows, *sheet.cols, *sheet.encodings.values()]
        assert {r.field for r in refs} <= known


@pytest.fixture
def workspace(tmp_path):
    shutil.copytree(DATA, tmp_path / "data")
    write_twb(tmp_path / "FundExposure.twb")
    return tmp_path


def test_regenerated_workspace_validates(workspace):
    assert validate_twb(workspace / "FundExposure.twb").ok


def test_renamed_csv_column_fails_naming_the_column(workspace):
    path = workspace / "data" / "holdings.csv"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("market_value,weight,", "market_value,wt,", 1), encoding="utf-8")
    report = validate_twb(workspace / "FundExposure.twb")
    assert not report.ok
    joined = "\n".join(report.problems)
    assert "'weight'" in joined
    assert "'wt'" in joined
    assert any("Sector Weight" in p and "[weight]" in p for p in report.problems)


def test_renamed_column_in_the_workbook_fails_naming_it(workspace):
    twb = workspace / "FundExposure.twb"
    twb.write_text(twb.read_text(encoding="utf-8").replace("[bench_weight]", "[bench_wt]"))
    report = validate_twb(twb)
    assert not report.ok
    assert any("bench_wt" in p for p in report.problems)


def test_a_changed_formula_is_reported(workspace):
    twb = workspace / "FundExposure.twb"
    twb.write_text(
        twb.read_text(encoding="utf-8").replace(
            'formula="SUM([weight])"', 'formula="AVG([weight])"'
        )
    )
    report = validate_twb(twb)
    assert any("'Sector Weight' formula" in p for p in report.problems)


def test_missing_data_file_and_unreadable_workbook_are_reported(workspace):
    (workspace / "data" / "layout_metrics.csv").unlink()
    report = validate_twb(workspace / "FundExposure.twb")
    assert any("layout_metrics.csv" in p for p in report.problems)
    broken = workspace / "bad.twb"
    broken.write_text("<workbook>", encoding="utf-8")
    assert not validate_twb(broken).ok


def test_exporting_twice_into_a_fresh_folder_matches(tmp_path, dataset):
    export_csvs(dataset, tmp_path)
    assert (tmp_path / "treemap_polygons.csv").read_bytes() == (
        DATA / "treemap_polygons.csv"
    ).read_bytes()


def test_treemap_sheet_reverses_the_y_axis_to_match_the_y_down_layouts():
    root = ET.fromstring(build_twb())
    sheet = next(w for w in root.iter("worksheet") if w.get("name") == "Treemap")
    enc = sheet.find("./table/style/style-rule[@element='axis']/encoding")
    assert enc is not None
    assert enc.get("reverse") == "true" and enc.get("scope") == "rows"
    assert enc.get("field") == "[polygons].[avg:y:qk]"
    other = next(w for w in root.iter("worksheet") if w.get("name") == "Algorithm Comparison")
    assert other.find("./table/style/style-rule") is None


def test_sector_calcs_are_only_checked_at_the_sector_grain_the_sheet_shows():
    sheet = next(w for w in WORKSHEETS if w.name == "Sector Contribution")
    assert [r.field for r in sheet.rows] == ["sector"]
    for name in ("Sector Weight", "Sector Active Weight", "Contribution"):
        assert CALC_BY_NAME[name].levels == {"holdings": ("sector",)}
        assert name in {r.field for r in sheet.cols}


def test_a_treemap_without_the_reversed_axis_is_reported(workspace):
    twb = workspace / "FundExposure.twb"
    text = twb.read_text(encoding="utf-8")
    start = text.index('<style-rule element="axis">')
    end = text.index("</style-rule>", start) + len("</style-rule>")
    twb.write_text(text[:start] + text[end:], encoding="utf-8")
    report = validate_twb(twb)
    assert any("'Treemap'" in p and "not reversed" in p for p in report.problems)
