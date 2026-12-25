"""The range-width check must recover gaps that were planted on purpose."""

import numpy as np
import polars as pl
import pytest

from pull_timing import feasibility
from pull_timing.feasibility import Schedule

RATES = np.array([0.46, 0.22, 0.09, 0.01, 0.14, 0.045, 0.005, 0.03])


@pytest.fixture(scope="module")
def plan():
    rng = np.random.default_rng(1)
    game = np.repeat(np.arange(300), 12)
    pitcher = rng.integers(0, 12, len(game))
    outing = pl.Series(game * 100 + pitcher).rank("dense").to_numpy().astype(int) - 1
    return Schedule(game, pitcher, outing, rng.random(len(game)) < 0.3)


def run(plan, planted):
    return feasibility.simulate(plan, RATES, planted, 0.003, (7,), sims=300, draws=400)


def test_planted_gap_is_recovered(plan):
    assert run(plan, 0.05)["average_found"] == pytest.approx(50, abs=5)


def test_no_gap_is_rarely_flagged(plan):
    result = run(plan, 0.0)
    assert result["average_found"] == pytest.approx(0, abs=5)
    assert result["flagged"] < 0.12
    assert result["range_held_truth"] > 0.9


def test_large_gap_is_nearly_always_flagged(plan):
    assert run(plan, 0.12)["flagged"] > 0.95


def test_detectable_reads_between_points():
    table = pl.DataFrame({"planted": [0.0, 10.0, 20.0], "flagged": [0.05, 0.7, 0.9]})
    assert feasibility.detectable(table) == pytest.approx(15.0)
    assert feasibility.detectable(table.head(2)) is None
