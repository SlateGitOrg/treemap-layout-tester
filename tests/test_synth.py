import json
from pathlib import Path

import pytest

from treemap_layout_tester.synth import MONTHS, generate, write_holdings_csv, write_truth

ROOT = Path(__file__).resolve().parents[1]


def test_shape_of_the_fund(dataset):
    frame = dataset.frame
    assert len(MONTHS) == 24 and dataset.months == list(MONTHS)
    assert frame["holding"].nunique() == 120
    per_sector = frame.groupby("sector")["holding"].nunique()
    assert len(per_sector) == 11
    assert per_sector.min() >= 4 and per_sector.max() <= 20
    assert sorted(frame["sector"].unique()) == [f"S{i:02d}" for i in range(1, 12)]


def test_weights_sum_to_one_each_month(dataset):
    sums = dataset.frame.groupby("month")[["weight", "bench_weight"]].sum()
    assert sums["weight"].tolist() == pytest.approx([1.0] * 24, abs=1e-3)
    assert sums["bench_weight"].tolist() == pytest.approx([1.0] * 24, abs=1e-3)


def test_momentum_holding_grows_five_times_over_months_8_to_14(dataset):
    holding = dataset.truth["momentum"]["holding"]
    mv = dataset.frame[dataset.frame["holding"] == holding].set_index("month")["market_value"]
    assert mv[MONTHS[13]] / mv[MONTHS[6]] == pytest.approx(5.0, rel=1e-6)
    assert dataset.truth["momentum"]["growth"] == 5.0


def test_planted_sector_gains_forty_percent_relative_weight(dataset):
    sector = dataset.truth["sector_gain"]["sector"]
    share = dataset.frame.groupby(["month", "sector"])["market_value"].sum()
    total = dataset.frame.groupby("month")["market_value"].sum()
    first = share[(MONTHS[0], sector)] / total[MONTHS[0]]
    last = share[(MONTHS[-1], sector)] / total[MONTHS[-1]]
    assert last / first == pytest.approx(1.4, abs=1e-4)
    assert dataset.truth["sector_gain"]["realised_ratio"] == pytest.approx(1.4, abs=1e-5)


def test_entries_and_exits_match_the_truth(dataset):
    truth = dataset.truth
    assert len(truth["exits"]) == 8 and len(truth["entries"]) == 6
    months_of = dataset.frame.groupby("holding")["month"].apply(set)
    for e in truth["exits"]:
        present = months_of[e["holding"]]
        assert MONTHS[e["first_absent_month"] - 2] in present
        assert not any(m in present for m in MONTHS[e["first_absent_month"] - 1 :])
    for e in truth["entries"]:
        present = months_of[e["holding"]]
        assert MONTHS[e["first_month"] - 1] in present
        assert not any(m in present for m in MONTHS[: e["first_month"] - 1])


def test_exits_and_entries_never_touch_the_momentum_holding(dataset):
    momentum = dataset.truth["momentum"]["holding"]
    moved = {e["holding"] for e in dataset.truth["exits"] + dataset.truth["entries"]}
    assert momentum not in moved
    assert dataset.frame[dataset.frame["holding"] == momentum]["month"].nunique() == 24


def test_same_seed_same_data_and_different_seed_differs():
    a, b, c = generate(7), generate(7), generate(8)
    assert a.frame.equals(b.frame) and a.truth == b.truth
    assert not a.frame.equals(c.frame)


def test_sector_names_are_generic_codes(dataset):
    assert all(s.startswith("S") and s[1:].isdigit() for s in dataset.frame["sector"].unique())


def test_committed_truth_matches_the_seed(dataset):
    committed = json.loads((ROOT / "data" / "truth.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(dataset.truth))


def test_csv_writers_are_deterministic(tmp_path, dataset):
    write_holdings_csv(dataset.frame, tmp_path / "a.csv")
    write_holdings_csv(generate(7).frame, tmp_path / "b.csv")
    write_truth(dataset.truth, tmp_path / "a.json")
    assert (tmp_path / "a.csv").read_bytes() == (tmp_path / "b.csv").read_bytes()
    assert json.loads((tmp_path / "a.json").read_text())["seed"] == 7
