import json
import re

import pytest
from typer.testing import CliRunner

from treemap_layout_tester.cli import app

runner = CliRunner()
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def run(*args):
    result = runner.invoke(app, list(args))
    text = " ".join(ANSI.sub("", result.output).split())
    return result.exit_code, text


def test_compare_prints_both_tables_and_the_momentum_track(dataset):
    code, text = run("compare", "--track", "momentum")
    assert code == 0
    assert "algorithm mean AR wtd AR mean dist readability" in text
    assert "AR cost % mean dist drift saved %" in text
    assert f"position of {dataset.truth['momentum']['holding']}" in text
    assert "2025-12" in text


def test_layout_lists_sectors_and_largest_holdings():
    code, text = run("layout", "--month", "2025-01", "--algorithm", "strip", "--top", "3")
    assert code == 0
    assert text.startswith("strip 2025-01: ")
    assert "S01" in text and "S11" in text


def test_layout_rejects_unknown_month_and_algorithm():
    assert run("layout", "--month", "1999-01")[0] != 0
    assert run("layout", "--month", "2025-01", "--algorithm", "nope")[0] != 0


def test_generate_writes_holdings_and_truth(tmp_path, dataset):
    code, text = run("generate", "--out", str(tmp_path))
    assert code == 0 and f"{len(dataset.frame)} holding-months" in text
    truth = json.loads((tmp_path / "truth.json").read_text())
    assert truth == json.loads(json.dumps(dataset.truth))
    assert (tmp_path / "holdings.csv").read_text().startswith("month,holding,sector,market_value")


def test_export_then_validate_round_trip(tmp_path):
    code, text = run("export", "--out", str(tmp_path))
    assert code == 0 and "FundExposure.twb" in text
    code, text = run("validate-twb", str(tmp_path / "FundExposure.twb"))
    assert code == 0 and text.endswith("workbook is valid")


def test_validate_fails_with_exit_code_one_on_a_broken_workbook(tmp_path):
    run("export", "--out", str(tmp_path))
    csv = tmp_path / "data" / "holdings.csv"
    csv.write_text(csv.read_text().replace(",weight,", ",wt,", 1))
    code, text = run("validate-twb", str(tmp_path / "FundExposure.twb"))
    assert code == 1
    assert "FAIL" in text and "'wt'" in text


def test_render_command_writes_a_png(tmp_path):
    out = tmp_path / "x.png"
    code, text = run("render", "--out", str(out), "--month-index", "9")
    assert code == 0 and out.exists() and "bytes" in text


@pytest.mark.parametrize("index", ["24", "0"])
def test_render_rejects_a_month_without_a_successor(tmp_path, index):
    code, _ = run("render", "--out", str(tmp_path / "x.png"), "--month-index", index)
    assert code != 0
