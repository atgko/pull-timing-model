from datetime import date

import numpy as np
import polars as pl
import pytest

from pull_timing import form, outcome

BASE = {"season": 2017, "date": date(2017, 5, 4)}


def fixed_expectation(monkeypatch, level=0.3):
    monkeypatch.setattr(outcome, "WEIGHTS", np.array([1.0]))
    monkeypatch.setattr(outcome, "predict", lambda rows, _: np.full((rows.height, 1), level))


def faced(gid, woba, pitcher="ace", pitteam="B"):
    count = len(woba)
    return pl.DataFrame({
        "gid": [gid] * count, "pitteam": pitteam, "pitcher": pitcher, "woba": woba,
        "pa_number": range(1, count + 1), "batter_number": range(1, count + 1),
    }).with_columns(**{k: pl.lit(v) for k, v in BASE.items()})  # fmt: skip


def test_day_uses_only_batters_before_the_decision(monkeypatch):
    fixed_expectation(monkeypatch)
    points = pl.DataFrame({"gid": "g", "pitteam": "B", "pa_number": [2, 3, 9]})
    day = form.add_day(points, faced("g", [1.3, 0.3, 9.0]), None)["day"].to_list()
    assert day == pytest.approx([1 / 241, 1 / 242, 0.0])


def noisy_league(rng, starts, spread, limit):
    """Starts that end early once enough damage is done, with a set amount of real form."""
    frames = []
    for i in range(starts):
        woba = 0.3 + rng.normal(0, spread) + rng.normal(0, 0.5, 18)
        damage = np.cumsum(woba - 0.3)
        gone = np.flatnonzero(damage[8:] > limit)
        frames.append(faced(f"g{i}", woba[: 9 + gone[0]] if len(gone) else woba, f"p{i}"))
    return pl.concat(frames)


@pytest.mark.parametrize("spread", [0.0, 0.15])
def test_managers_reacting_to_results_do_not_look_like_form(monkeypatch, spread):
    fixed_expectation(monkeypatch)
    rows = noisy_league(np.random.default_rng(1), 4_000, spread, limit=1.5)
    pairs = form.shared_parts(form.halves(rows, None))["same day"]
    best, error = form.shared_variance(pairs)
    # Real form comes out a little low, because hittable starters face fewer late batters.
    assert best < spread**2 + 3 * error
    assert (best > 4 * error) == (spread > 0)


def test_pairs_come_from_the_next_start_and_the_other_starter():
    starts = pl.DataFrame({
        "gid": ["g1", "g1", "g2"], "pitteam": ["B", "C", "B"], "pitcher": ["ace", "foe", "ace"],
        "season": 2017, "date": [date(2017, 5, 1), date(2017, 5, 1), date(2017, 5, 6)],
        "early": [1.0, 2.0, 3.0], "late": [10.0, 20.0, 30.0], "late_n": [8, 8, 8],
    })  # fmt: skip
    pairs = form.shared_parts(starts)
    assert pairs["same day"]["product"].to_list() == [10.0, 40.0, 90.0]
    assert pairs["next start"]["product"].to_list() == [30.0]
    assert sorted(pairs["other starter"]["product"]) == [20.0, 20.0]


def test_command_reports_each_pairing(monkeypatch, capsys):
    fixed_expectation(monkeypatch)
    rows = noisy_league(np.random.default_rng(2), 60, 0.1, limit=5.0)
    monkeypatch.setattr(form, "load_results", lambda *_: None)
    monkeypatch.setattr(form, "starter_rows", lambda *_: rows.with_columns(
        (pl.col("gid").str.slice(1).cast(pl.Int64) // 2).cast(pl.String).alias("gid"),
        (pl.col("gid").str.slice(1).cast(pl.Int64) % 2).cast(pl.String).alias("pitteam"),
        pl.lit("ace").alias("pitcher")))  # fmt: skip
    monkeypatch.setattr(outcome, "fit", lambda *_: None)
    assert form.main([]) == 0
    printed = capsys.readouterr().out
    assert all(name in printed for name in ("same day", "next start", "other starter"))
