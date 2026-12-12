# treemap-layout-tester

[![CI](https://github.com/SlateGitOrg/treemap-layout-tester/actions/workflows/ci.yml/badge.svg)](https://github.com/SlateGitOrg/treemap-layout-tester/actions/workflows/ci.yml)

![treemap-layout-tester](assets/hero.png)

Four treemap layouts (squarified, ordered squarified, strip, slice-and-dice) for a monthly fund-exposure report, scored on aspect ratio and on month-to-month layout drift. Layout correctness is property-tested (tiles cover their parent exactly, areas are proportional to value), the stability against aspect-ratio trade-off is measured on a seeded 24-month fund, and the layouts are exported as polygons behind a generated, statically validated Tableau workbook. All data is synthetic.

## The problem

An investment committee reviews a monthly treemap of fund exposure: sector, then holding; area is market value, colour is active weight against the benchmark. Tableau's treemap sorts by size and lays everything out again each month, so a holding that grows jumps to another corner and the committee cannot see what changed without reading every label. With 120 holdings, small positions also become slivers.

This project builds layouts that keep positions stable, states the price in aspect ratio, and delivers the result in Tableau as polygon marks.

## How it works

```mermaid
flowchart LR
    A[Monthly holdings<br/>stable sort key] --> B[Four treemap layouts]
    B --> C[Tiling invariant checks]
    B --> D[Layout metrics<br/>aspect, drift, readability]
    D --> E[Stability vs aspect-ratio<br/>comparison]
    B --> F[Polygon CSVs]
    D --> F
    F --> G[Tableau workbook<br/>validated against the CSVs]
```

- `layouts.py` lays out a two-level hierarchy (sectors, then holdings) on a 100 x 100 canvas with the origin at the top left. `squarified` sorts by value (ties by id); the other three use the stable key (sector, holding id), so order never depends on value and a new holding takes its key position.
- `metrics.py` computes mean and value-weighted aspect ratio, the mean Euclidean distance of (x, y, w, h) between consecutive months over holdings present in both (entries and exits are counted separately), and readability: 1 - direction changes / (n - 2) along the key order.
- `synth.py` builds one fund with 11 sectors, 120 holdings and 24 month-ends. Planted and recorded in `data/truth.json`: one holding grows 5x over months 8-14, one sector gains 40 % relative weight, 8 holdings exit and 6 enter.
- `export.py`, `twb.py` and `twb_registry.py` write the CSVs and generate `tableau/FundExposure.twb` from a field registry; `validate.py` and `evaluator.py` check the workbook.

## Quick start

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"

treemap-layout-tester generate --out data       # holdings.csv and truth.json
treemap-layout-tester layout --month 2024-10 --algorithm squarified
treemap-layout-tester compare --track momentum
treemap-layout-tester export --out tableau      # CSVs and FundExposure.twb
treemap-layout-tester render --out assets/two_months.png
treemap-layout-tester validate-twb tableau/FundExposure.twb
pytest
```

`numpy` is pinned exactly (`numpy==2.5.5`) because the seeded data, `data/truth.json` and the committed CSVs come from numpy Generator streams, which numpy does not keep stable across releases; regenerate them when bumping the pin. `constraints.txt` pins every other dependency too (CI installs with `pip install -c constraints.txt -e ".[dev]"`); the header there has the command that regenerates it.

Open `tableau/FundExposure.twb` in Tableau Desktop; it reads the CSVs in `tableau/data/` by relative path. The workbook is generated and validated statically here (it has not been opened in Tableau by this repository's tests).

## Example output

`treemap-layout-tester compare` on the seeded fund (seed 7, 24 months):

```text
algorithm             mean AR   wtd AR  mean dist  readability
squarified              1.436    1.399     11.327        0.556
ordered_squarified      2.118    1.757      3.039        0.519
strip                   3.144    2.581      4.557        0.871
slice_and_dice          3.514    3.380      1.094        1.000

algorithm             mean AR  AR cost %  mean dist  drift saved %
squarified              1.436        0.0     11.327            0.0
ordered_squarified      2.118       47.5      3.039           73.2
strip                   3.144      119.0      4.557           59.8
slice_and_dice          3.514      144.7      1.094           90.3
```

Ordered squarified removes 73 % of the drift at a 47 % higher mean aspect ratio. Slice-and-dice is the most stable and the least readable as shapes.

Position of the momentum holding (H120, planted 5x growth over months 8-14), `compare --track momentum`, x y w h, months 2024-06 to 2025-02:

```text
month    squarified                    ordered_squarified
2024-06  75.8 69.0 6.5 8.9             92.8 91.8 7.2 8.2
2024-07  76.0 87.6 6.1 8.5             93.3 92.3 6.7 7.7
2024-08  81.6 81.5 5.9 11.1            92.5 91.3 7.5 8.7
2024-09  75.0 62.6 12.3 6.6            91.3 90.6 8.7 9.4
2024-10  74.6 62.5 13.1 7.8            89.4 90.3 10.6 9.7
2024-11  59.8 73.4 14.3 9.2            88.4 88.6 11.6 11.4
2024-12  59.7 62.6 15.0 10.7           87.1 87.5 12.9 12.5
2025-01  58.8 62.7 16.3 12.4           82.9 88.1 17.1 11.9
2025-02  58.1 62.5 18.4 13.9           81.8 86.0 18.2 14.0
```

Under squarified the tile jumps between corners of the canvas (month 7 to 8: y 87.6 to 81.5, month 10 to 11: x 74.6 to 59.8); under ordered squarified it stays in its sector corner and grows steadily.

`treemap-layout-tester layout --month 2024-10 --algorithm squarified --top 5` (sector table abridged):

```text
squarified 2024-10: 112 holdings in 11 sectors
sector         x       y       w       h
S01        39.07   62.47   22.32   37.53
S02        70.72   32.61   29.28   29.85
...
holding  sector         x       y       w       h     AR
H050     S05         0.00   68.35   18.72   31.65   1.69
H105     S09        61.39   82.11   23.32   17.89   1.30
H005     S01        39.07   62.47   22.32   14.84   1.50
H026     S03        39.07    0.00   17.28   16.71   1.03
H081     S07         0.00   35.79   16.75   16.64   1.01
```

`treemap-layout-tester render`: months 10 and 11, squarified (left) beside ordered squarified (right), colour is active weight, the momentum holding is outlined.

![Two months under squarified and ordered squarified](assets/two_months.png)

## Design decisions

- **Stable key instead of value order.** Ordered algorithms sort by (sector, holding id). Layout drift becomes the cost of value changes only, and a holding that enters takes its key position. The cost is aspect ratio: tiles can no longer be arranged by size.
- **Squarified is the baseline, not the answer.** It has the best aspect ratio by construction (mean 1.44) and the most drift (11.3 canvas units a month). The committee gets the measured price of each alternative instead of a single recommended layout.
- **Polygons, not Tableau's treemap.** Tableau's built-in treemap cannot take a precomputed layout. Exporting four-vertex polygons (`point_order` 1-4, clockwise when y points down, as in the layout coordinates) lets any of the four layouts be drawn with a polygon mark and a path shelf. The `Treemap` sheet reverses its vertical axis so the view matches the layout (Tableau's y axis points up; without the reversal the treemap would plot mirrored). `validate-twb` fails if that reversal is missing.
- **Polygon CSV covers months 6-15 only.** Four layouts x four vertices x about 115 holdings is 1.8k rows a month, and each row repeats `weight`, `bench_weight` and `return` because the workbook's `Active Weight` is computed on this source; all 24 months would not fit the 1.5 MB budget for the data folder. The window holds the whole planted momentum run. `holdings.csv` and `layout_metrics.csv` cover all 24 months.
- **Calculated fields live where the grain is right.** Polygon rows repeat a holding's weight four times, so sums over them would be 4x. `Sector Weight`, `Sector Active Weight` and `Contribution` are defined on the one-row-per-holding `holdings` source and shown on the `Sector Contribution` sheet, one bar per sector (at holding grain they would just repeat the holding's own weight). `Active Weight` uses `MIN`, is valid on both sources and colours the treemap at holding grain. The workbook has no month-over-month mover table: nothing in the data measures movement apart from the layout metrics.
- **Workbook validated by recomputation.** `validate-twb` checks the XML against the CSV headers and the registry, then evaluates each calculated field's formula (`MIN`, `SUM`, arithmetic) on every mark at the grain a worksheet shows it (holding for `Active Weight`, sector for the others) and compares it with an independent NumPy reference.

## Testing

```bash
GITHUB_ACTIONS=true CI=true COLUMNS=80 pytest
```

106 tests pass. They cover:

- hand-traced squarified (6, 6, 4, 3, 2, 2, 1 in 6 x 4), strip and slice-and-dice layouts;
- hypothesis properties on random two-level hierarchies for all four algorithms: no overlap above 1e-9, leaf areas summing to the canvas, area proportional to value, children inside their sector;
- the metrics, including readability fixtures and entry/exit counting;
- the planted patterns in the synthetic data (exact 5x growth, 1.4 sector ratio, 8 exits, 6 entries);
- the seeded comparison (squarified lowest aspect ratio, slice-and-dice lowest drift, every ordered layout at most half of squarified's drift);
- polygon geometry (four clockwise vertices whose shoelace area matches the layout's true w x h within the 2-decimal rounding), the reversed treemap axis, byte-identical CSVs for the same seed, the size budget, workbook validation and a renamed-column fixture that fails by name.

## Project layout

```text
src/treemap_layout_tester/
  layouts.py        four algorithms and the two-level hierarchy
  metrics.py        aspect ratio, distance change, readability
  synth.py          seeded fund with planted patterns
  compare.py        per-month metrics, summaries, trade-off table
  export.py         polygon, holdings and metrics CSVs
  twb_registry.py   fields, calculated fields, worksheets, dashboard
  twb.py            workbook XML generator
  evaluator.py      MIN/SUM/arithmetic formula evaluator
  validate.py       static and numeric workbook checks
  render.py         two-month PNG
  cli.py            typer commands
tableau/            FundExposure.twb and data/*.csv
data/truth.json     planted patterns for seed 7
assets/             rendered example
tests/
```

## License

MIT
