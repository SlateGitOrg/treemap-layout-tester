"""Command line interface: generate, layout, compare, export, render, validate-twb."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import typer

from .compare import (
    format_summary_table,
    format_trade_off_table,
    layout_all,
    month_metrics,
    summarise,
    trade_off,
)
from .export import export_csvs
from .layouts import ALGORITHMS, layout_hierarchy
from .render import render_png
from .synth import DEFAULT_SEED, Dataset, generate, write_holdings_csv, write_truth
from .twb import WORKBOOK_NAME, write_twb
from .validate import validate_twb

app = typer.Typer(add_completion=False, no_args_is_help=True, help=__doc__)

SeedOption = typer.Option(DEFAULT_SEED, "--seed", help="Seed of the synthetic fund.")


@lru_cache(maxsize=4)
def _dataset(seed: int) -> Dataset:
    """The seeded fund; cached because commands only read it."""
    return generate(seed)


@app.command("generate")
def generate_cmd(
    out: Path = typer.Option(Path("data"), "--out", help="Folder for holdings.csv and truth.json."),
    seed: int = SeedOption,
) -> None:
    """Write the synthetic holdings table and the planted truth."""
    ds = _dataset(seed)
    write_holdings_csv(ds.frame, out / "holdings.csv")
    write_truth(ds.truth, out / "truth.json")
    typer.echo(
        f"{len(ds.frame)} holding-months over {len(ds.months)} months written to {out}; "
        f"momentum holding {ds.truth['momentum']['holding']}, "
        f"growing sector {ds.truth['sector_gain']['sector']}"
    )


@app.command("layout")
def layout_cmd(
    month: str = typer.Option(..., "--month", help="Month label, for example 2025-01."),
    algorithm: str = typer.Option("squarified", "--algorithm"),
    top: int = typer.Option(10, "--top", help="Number of largest holdings to list."),
    seed: int = SeedOption,
) -> None:
    """Print the sector rectangles and the largest holdings of one layout."""
    ds = _dataset(seed)
    if month not in ds.months:
        raise typer.BadParameter(f"unknown month {month!r}", param_hint="--month")
    if algorithm not in ALGORITHMS:
        raise typer.BadParameter(f"choose from {', '.join(ALGORITHMS)}", param_hint="--algorithm")
    lay = layout_hierarchy(ds.holdings_in(month), algorithm)
    typer.echo(f"{algorithm} {month}: {len(lay.leaves)} holdings in {len(lay.sectors)} sectors")
    typer.echo(f"{'sector':<8}{'x':>8}{'y':>8}{'w':>8}{'h':>8}")
    for name, (x, y, w, h) in sorted(lay.sectors.items()):
        typer.echo(f"{name:<8}{x:>8.2f}{y:>8.2f}{w:>8.2f}{h:>8.2f}")
    typer.echo("")
    typer.echo(f"{'holding':<9}{'sector':<8}{'x':>8}{'y':>8}{'w':>8}{'h':>8}{'AR':>7}")
    biggest = sorted(lay.leaves, key=lambda lf: (-lf.value, lf.holding))[:top]
    for lf in biggest:
        typer.echo(
            f"{lf.holding:<9}{lf.sector:<8}{lf.x:>8.2f}{lf.y:>8.2f}{lf.w:>8.2f}{lf.h:>8.2f}"
            f"{lf.aspect:>7.2f}"
        )


@app.command("compare")
def compare_cmd(
    seed: int = SeedOption,
    track: str = typer.Option(
        "",
        "--track",
        help="Holding id (or 'momentum') whose position is listed by month.",
    ),
) -> None:
    """Metrics per algorithm over the 24 months and the stability/aspect-ratio table."""
    ds = _dataset(seed)
    layouts = layout_all(ds)
    summaries = summarise(month_metrics(ds, layouts))
    typer.echo(format_summary_table(summaries))
    typer.echo("")
    typer.echo(format_trade_off_table(trade_off(summaries)))
    if track:
        holding = ds.truth["momentum"]["holding"] if track == "momentum" else track
        typer.echo("")
        typer.echo(f"position of {holding} (x, y, w, h)")
        typer.echo(f"{'month':<9}{'squarified':<30}{'ordered_squarified':<30}")
        for month in ds.months:
            cells = []
            for name in ("squarified", "ordered_squarified"):
                leaf = layouts[name][month].by_holding().get(holding)
                cells.append(
                    "-" if leaf is None else "{:.1f} {:.1f} {:.1f} {:.1f}".format(*leaf.rect)
                )
            typer.echo(f"{month:<9}{cells[0]:<30}{cells[1]:<30}")


@app.command("export")
def export_cmd(
    out: Path = typer.Option(Path("tableau"), "--out", help="Tableau folder."),
    seed: int = SeedOption,
) -> None:
    """Write the CSVs to <out>/data and the workbook to <out>/FundExposure.twb."""
    ds = _dataset(seed)
    paths = export_csvs(ds, out / "data")
    twb = write_twb(out / WORKBOOK_NAME)
    for path in [*paths.values(), twb]:
        typer.echo(f"{path} {path.stat().st_size} bytes")


@app.command("render")
def render_cmd(
    out: Path = typer.Option(Path("assets/two_months.png"), "--out"),
    month_index: int = typer.Option(10, "--month-index", help="First of the two months, 1-24."),
    seed: int = SeedOption,
) -> None:
    """PNG of two consecutive months, squarified beside ordered squarified."""
    ds = _dataset(seed)
    try:
        # Only the two months drawn are laid out; render_png rejects an index without a successor.
        pair = ds.months[month_index - 1 : month_index + 1]
        path = render_png(ds, layout_all(ds, pair), month_index, out)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--month-index") from exc
    typer.echo(f"{path} {path.stat().st_size} bytes")


@app.command("validate-twb")
def validate_cmd(
    twb: Path = typer.Argument(Path("tableau") / WORKBOOK_NAME, help="Workbook to check."),
    data_dir: Path | None = typer.Option(None, "--data-dir", help="Default: <twb folder>/data."),
) -> None:
    """Static checks plus a recomputation of every calculated field against Python."""
    report = validate_twb(twb, data_dir)
    for line in report.checks:
        typer.echo(f"ok    {line}")
    for line in report.problems:
        typer.echo(f"FAIL  {line}")
    if not report.ok:
        typer.echo(f"{len(report.problems)} problem(s)")
        raise typer.Exit(1)
    typer.echo("workbook is valid")
