"""Tests for exits against the average manager, on made-up starts."""

import numpy as np
import polars as pl
import pytest
from test_value import window_frame

from pull_timing import hooks


def played(rng, patience, starts=600, rally=0.0):
    """Starts by two teams. patience lowers team T1's chance of a pull, in log-odds.

    rally is how much each run on the board raises everyone's chance of a pull.
    """
    faced = 18
    frame = window_frame(rng, starts, faced=faced).with_columns(day=pl.lit(0.0))
    number = frame["gid"].str.slice(1).cast(pl.Int64).to_numpy()
    runs = rng.integers(0, 6, starts)[number]
    step = frame["pa_number"].to_numpy() - 9
    odds = -4 + 0.3 * step + rally * (runs - 2.5) - patience * (number % 2)
    wants = rng.random(len(odds)) < 1 / (1 + np.exp(-odds))
    frame = frame.with_columns(
        pl.Series("pulled", wants),
        pl.Series("runs", runs),
        pl.lit(0).alias("projected"),
        pl.Series("lead", rng.integers(-4, 5, starts)[number]),
        pl.Series("pitteam", [f"T{n % 2}" for n in number]),
    ).sort("gid", "pa_number")
    before = pl.col("pulled").cast(pl.Int64).cum_sum().over("gid") - pl.col("pulled")
    return frame.filter(before == 0)


def by_team(frame):
    longer = hooks.batters_longer(frame)
    return dict(longer.group_by("pitteam").agg(pl.col("batters_longer").mean()).rows())


def test_patient_team_is_longer_by_about_the_real_difference():
    frame = played(np.random.default_rng(1), patience=1.0, starts=3_000)
    found = by_team(frame)
    faced = frame.group_by("gid", "pitteam").agg((~pl.col("pulled")).sum().alias("n"))
    real = dict(faced.group_by("pitteam").agg(pl.col("n").mean()).rows())
    assert found["T1"] - found["T0"] == pytest.approx(real["T1"] - real["T0"], abs=0.4)
    assert found["T1"] > 0.5 > -0.5 > found["T0"]


def test_teams_that_only_differ_in_luck_come_out_even():
    # Everyone reacts to runs alike, and T1 happens to give up more of them.
    frame = played(np.random.default_rng(2), patience=0.0, starts=4_000, rally=0.6)
    unlucky = (pl.col("pitteam") == "T0") | (pl.col("runs") >= 3)
    frame = frame.filter(unlucky)
    faced = frame.group_by("gid", "pitteam").agg((~pl.col("pulled")).sum().alias("n"))
    real = dict(faced.group_by("pitteam").agg(pl.col("n").mean()).rows())
    found = by_team(frame)
    assert real["T1"] < real["T0"] - 1
    assert abs(found["T1"] - found["T0"]) < 0.4


def test_league_averages_zero_in_each_season():
    first = played(np.random.default_rng(3), patience=1.0)
    second = played(np.random.default_rng(4), patience=0.0).with_columns(
        pl.lit(2018).alias("season")
    )
    longer = hooks.batters_longer(pl.concat([first, second]))
    means = longer.group_by("season").agg(pl.col("batters_longer").mean())["batters_longer"]
    assert means.to_list() == pytest.approx([0, 0], abs=0.35)
    assert longer.height == 1_200


def test_batters_to_come_counts_the_one_at_the_plate():
    frame = pl.DataFrame({
        "gid": "g", "pitteam": "B", "starter": "ace", "season": 2017, "pa_number": [10, 11, 12],
        "pulled": [False, False, True],
    })  # fmt: skip
    assert hooks.to_come(frame).tolist() == [2, 1, 0]


def test_command_checks_the_fit_without_naming_a_team(monkeypatch, capsys):
    frame = played(np.random.default_rng(5), patience=1.0)
    monkeypatch.setattr(hooks, "load_frame", lambda _: frame)
    assert hooks.main([]) == 0
    printed = capsys.readouterr().out
    assert "average manager" in printed and "expected_pulls" in printed
    assert "T0" not in printed and "pitteam" not in printed
