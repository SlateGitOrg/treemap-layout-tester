import pytest

from treemap_layout_tester.compare import layout_all, month_metrics, summarise
from treemap_layout_tester.synth import generate


@pytest.fixture(scope="session")
def dataset():
    return generate(7)


@pytest.fixture(scope="session")
def layouts(dataset):
    return layout_all(dataset)


@pytest.fixture(scope="session")
def summaries(dataset, layouts):
    return {s.algorithm: s for s in summarise(month_metrics(dataset, layouts))}
