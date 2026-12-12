import itertools
import math

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from treemap_layout_tester.layouts import ALGORITHMS, CANVAS, Holding, layout_hierarchy

values = st.floats(min_value=0.01, max_value=100, allow_nan=False, allow_infinity=False)
hierarchies = st.lists(st.lists(values, min_size=1, max_size=15), min_size=1, max_size=12)

PROFILE = settings(
    max_examples=60,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)


def build(groups):
    return [
        Holding(f"H{g:02d}-{i:02d}", f"S{g:02d}", v)
        for g, vs in enumerate(groups)
        for i, v in enumerate(vs)
    ]


def overlap(a, b):
    dx = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    dy = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(dx, 0.0) * max(dy, 0.0)


@pytest.mark.parametrize("algorithm", sorted(ALGORITHMS))
@PROFILE
@given(groups=hierarchies)
def test_leaves_tile_the_canvas_exactly(algorithm, groups):
    lay = layout_hierarchy(build(groups), algorithm)
    rects = [lf.rect for lf in lay.leaves]
    assert len(rects) == sum(len(g) for g in groups)
    for a, b in itertools.combinations(rects, 2):
        assert overlap(a, b) < 1e-9
    total = math.fsum(w * h for _, _, w, h in rects)
    assert total == pytest.approx(CANVAS * CANVAS, rel=1e-9)


@pytest.mark.parametrize("algorithm", sorted(ALGORITHMS))
@PROFILE
@given(groups=hierarchies)
def test_area_is_proportional_to_value(algorithm, groups):
    lay = layout_hierarchy(build(groups), algorithm)
    ratios = [lf.w * lf.h / lf.value for lf in lay.leaves]
    assert max(ratios) == pytest.approx(min(ratios), rel=1e-9)


@pytest.mark.parametrize("algorithm", sorted(ALGORITHMS))
@PROFILE
@given(groups=hierarchies)
def test_children_stay_inside_their_sector(algorithm, groups):
    lay = layout_hierarchy(build(groups), algorithm)
    eps = 1e-9
    for lf in lay.leaves:
        sx, sy, sw, sh = lay.sectors[lf.sector]
        assert lf.x >= sx - eps and lf.y >= sy - eps
        assert lf.x + lf.w <= sx + sw + eps
        assert lf.y + lf.h <= sy + sh + eps
