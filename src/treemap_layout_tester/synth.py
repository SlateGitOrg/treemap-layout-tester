"""Seeded synthetic fund: 11 sectors, 120 holdings, 24 month-ends, planted patterns.

Planted and recorded in ``truth.json``:

* one holding grows exactly 5x over months 8-14 (the "momentum" holding);
* one sector gains 40 % relative weight between month 1 and month 24 (the drift is solved so
  the realised ratio is 1.4 to six decimals);
* 8 holdings exit and 6 enter at known months.

Everything here is synthetic. Sector names are generic codes, not a classification scheme.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .layouts import Holding

N_SECTORS = 11
N_HOLDINGS = 120
N_MONTHS = 24
MIN_PER_SECTOR = 4
MAX_PER_SECTOR = 20
VALUE_SIGMA = 1.0
MONTHLY_SIGMA = 0.06
MOMENTUM_GROWTH = 5.0
MOMENTUM_FIRST, MOMENTUM_LAST = 8, 14
SECTOR_GAIN = 1.4
N_EXITS = 8
N_ENTRIES = 6
DEFAULT_SEED = 7

MONTHS: tuple[str, ...] = tuple(f"{2024 + i // 12}-{i % 12 + 1:02d}" for i in range(N_MONTHS))

COLUMNS = ["month", "holding", "sector", "market_value", "weight", "bench_weight", "return"]


@dataclass
class Dataset:
    """Holdings by month plus the planted truth."""

    seed: int
    frame: pd.DataFrame
    truth: dict
    _by_month: dict[str, list[Holding]] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        for month, part in self.frame.groupby("month", sort=True):
            self._by_month[str(month)] = [
                Holding(str(r.holding), str(r.sector), float(r.market_value))
                for r in part.itertuples()
            ]

    @property
    def months(self) -> list[str]:
        return list(self._by_month)

    def holdings_in(self, month: str) -> list[Holding]:
        return self._by_month[month]


def _sector_counts(rng: np.random.Generator) -> list[int]:
    spare = N_HOLDINGS - MIN_PER_SECTOR * N_SECTORS
    extra = rng.multinomial(spare, rng.dirichlet(np.full(N_SECTORS, 2.0)))
    counts = [MIN_PER_SECTOR + int(e) for e in extra]
    while max(counts) > MAX_PER_SECTOR:
        hi, lo = counts.index(max(counts)), counts.index(min(counts))
        counts[hi] -= 1
        counts[lo] += 1
    return counts


def _presence(entry: dict[int, int], exit_: dict[int, int]) -> np.ndarray:
    """Boolean matrix (month, holding): is the holding in the fund that month."""
    present = np.ones((N_MONTHS, N_HOLDINGS), dtype=bool)
    for j, first in entry.items():
        present[: first - 1, j] = False
    for j, first_absent in exit_.items():
        present[first_absent - 1 :, j] = False
    return present


def _choose_events(
    rng: np.random.Generator, sector_idx: np.ndarray
) -> tuple[dict[int, int], dict[int, int]]:
    """Pick entering and exiting holdings (index -> month) keeping 3+ holdings per sector."""
    while True:
        picks = rng.choice(N_HOLDINGS, size=N_ENTRIES + N_EXITS, replace=False)
        entry = {int(j): int(rng.integers(3, 21)) for j in picks[:N_ENTRIES]}
        exit_ = {int(j): int(rng.integers(4, 24)) for j in picks[N_ENTRIES:]}
        present = _presence(entry, exit_)
        per_sector = np.stack([present[:, sector_idx == s].sum(axis=1) for s in range(N_SECTORS)])
        if per_sector.min() >= 3:
            return entry, exit_


def _sector_ratio(
    values: np.ndarray, present: np.ndarray, sector_idx: np.ndarray, sector: int
) -> float:
    shares = np.where(present, values, 0.0)
    own = shares[:, sector_idx == sector].sum(axis=1) / shares.sum(axis=1)
    return float(own[-1] / own[0])


def generate(seed: int = DEFAULT_SEED) -> Dataset:
    """Build the synthetic fund for a seed."""
    rng = np.random.default_rng(seed)
    counts = _sector_counts(rng)
    sector_idx = np.repeat(np.arange(N_SECTORS), counts)
    entry, exit_ = _choose_events(rng, sector_idx)
    present = _presence(entry, exit_)
    planted_sector = int(rng.integers(0, N_SECTORS))

    base = np.exp(math.log(5e7) + rng.normal(0.0, VALUE_SIGMA, N_HOLDINGS))
    eps = rng.normal(0.0, MONTHLY_SIGMA, (N_MONTHS, N_HOLDINGS))
    bench_base = np.exp(np.random.default_rng([seed, 1]).normal(0.0, VALUE_SIGMA, N_HOLDINGS))

    eligible = [
        j
        for j in range(N_HOLDINGS)
        if j not in entry and j not in exit_ and sector_idx[j] != planted_sector
    ]
    median = float(np.median(base[eligible]))
    momentum = min(eligible, key=lambda j: (abs(base[j] - median), j))
    eps[MOMENTUM_FIRST - 1 : MOMENTUM_LAST, momentum] = math.log(MOMENTUM_GROWTH) / (
        MOMENTUM_LAST - MOMENTUM_FIRST + 1
    )
    in_planted = sector_idx == planted_sector

    def values_for(drift: float) -> np.ndarray:
        e = eps.copy()
        e[1:, in_planted] += drift
        return base * np.exp(np.cumsum(e, axis=0))

    lo, hi = -0.2, 0.2
    for _ in range(80):
        mid = (lo + hi) / 2
        if _sector_ratio(values_for(mid), present, sector_idx, planted_sector) < SECTOR_GAIN:
            lo = mid
        else:
            hi = mid
    drift = (lo + hi) / 2
    e = eps.copy()
    e[1:, in_planted] += drift
    values = base * np.exp(np.cumsum(e, axis=0))
    returns = np.exp(e) - 1.0
    for j, first in entry.items():
        returns[first - 1, j] = 0.0
    ratio = _sector_ratio(values, present, sector_idx, planted_sector)

    shown = np.where(present, np.round(values, 2), 0.0)
    weights = shown / shown.sum(axis=1, keepdims=True)
    bench = np.where(present, bench_base, 0.0)
    bench = bench / bench.sum(axis=1, keepdims=True)

    holding_ids = [f"H{j + 1:03d}" for j in range(N_HOLDINGS)]
    sector_ids = [f"S{int(s) + 1:02d}" for s in sector_idx]
    rows = []
    for t, month in enumerate(MONTHS):
        for j in range(N_HOLDINGS):
            if not present[t, j]:
                continue
            rows.append(
                (
                    month,
                    holding_ids[j],
                    sector_ids[j],
                    float(shown[t, j]),
                    round(float(weights[t, j]), 5),
                    round(float(bench[t, j]), 5),
                    round(float(returns[t, j]), 4),
                )
            )
    frame = pd.DataFrame(rows, columns=COLUMNS)
    truth = {
        "seed": seed,
        "sectors": N_SECTORS,
        "holdings": N_HOLDINGS,
        "months": list(MONTHS),
        "momentum": {
            "holding": holding_ids[momentum],
            "sector": sector_ids[momentum],
            "first_growth_month": MOMENTUM_FIRST,
            "last_growth_month": MOMENTUM_LAST,
            "growth": MOMENTUM_GROWTH,
        },
        "sector_gain": {
            "sector": f"S{planted_sector + 1:02d}",
            "target_ratio": SECTOR_GAIN,
            "realised_ratio": round(ratio, 6),
        },
        "entries": [
            {"holding": holding_ids[j], "sector": sector_ids[j], "first_month": m}
            for j, m in sorted(entry.items(), key=lambda kv: (kv[1], kv[0]))
        ],
        "exits": [
            {"holding": holding_ids[j], "sector": sector_ids[j], "first_absent_month": m}
            for j, m in sorted(exit_.items(), key=lambda kv: (kv[1], kv[0]))
        ],
    }
    return Dataset(seed=seed, frame=frame, truth=truth)


def write_holdings_csv(frame: pd.DataFrame, path: Path) -> None:
    """Write the holdings table with fixed number formats."""
    out = frame.copy()
    out["market_value"] = out["market_value"].map("{:.2f}".format)
    out["weight"] = out["weight"].map("{:.5f}".format)
    out["bench_weight"] = out["bench_weight"].map("{:.5f}".format)
    out["return"] = out["return"].map("{:.4f}".format)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False, lineterminator="\n")


def write_truth(truth: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(truth, indent=2, sort_keys=True) + "\n", encoding="utf-8")
