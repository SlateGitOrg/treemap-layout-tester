import pytest

from treemap_layout_tester.render import render_png

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_png_is_written_and_under_250_kb(tmp_path, dataset, layouts):
    out = render_png(dataset, layouts, 10, tmp_path / "pair.png")
    data = out.read_bytes()
    assert data.startswith(PNG_MAGIC)
    assert 5_000 < len(data) < 250_000


def test_last_month_has_no_following_month(tmp_path, dataset, layouts):
    with pytest.raises(ValueError, match="no following month"):
        render_png(dataset, layouts, 24, tmp_path / "x.png")


def test_committed_example_image_is_within_budget():
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "assets" / "two_months.png"
    assert path.read_bytes().startswith(PNG_MAGIC)
    assert path.stat().st_size < 250_000


def test_two_month_layouts_draw_the_same_picture_as_all_months(tmp_path, dataset, layouts):
    from treemap_layout_tester.compare import layout_all

    full = render_png(dataset, layouts, 10, tmp_path / "full.png")
    pair = render_png(dataset, layout_all(dataset, dataset.months[9:11]), 10, tmp_path / "pair.png")
    assert pair.read_bytes() == full.read_bytes()
