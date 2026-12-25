"""Tests on made-up results, where the right answer is known."""

import numpy as np
import polars as pl
import pytest

from pull_timing import leverage


def make_games(rng, teams=6, seasons=(2025,), games=160, gap=None):
    """Totals per team-game with noise, and a planted high-leverage miss for some teams."""
    rows = []
    for season in seasons:
        for team in range(teams):
            shift = (gap or {}).get((season, f"T{team}"), 0.0)
            for game in range(games):
                rows.append({"season": season, "team": f"T{team}",
                             "gid": f"PRK{season}{team:02}{game:03}", "high_n": 4, "low_n": 9,
                             "high_sum": 4 * shift + rng.normal(0, 1.0),
                             "low_sum": rng.normal(0, 1.5)})  # fmt: skip
    return pl.DataFrame(rows)


def test_regression_recovers_expected_and_ignores_own_season():
    rng = np.random.default_rng(1)
    n = 30_000
    rows = pl.DataFrame({name: rng.normal(0, 0.03, n) for name in leverage.TERMS}).with_columns(
        pl.Series("season", rng.integers(2015, 2020, n)), pl.lit("regular").alias("gametype"))
    truth = 0.3 + rows["reliever_gap"].to_numpy() + 0.5 * rows["hitter_gap"].to_numpy()
    woba = truth + rng.normal(0, 0.05, n)
    first = leverage.expected(rows, woba)
    assert np.abs(first - truth).max() < 0.01
    own = (rows["season"] == 2017).to_numpy()
    changed = leverage.expected(rows, np.where(own, 5.0, woba))
    assert np.allclose(first[own], changed[own])
    assert not np.allclose(first[~own], changed[~own])


def test_planted_team_gap_is_found_and_others_are_not():
    games = make_games(np.random.default_rng(2), gap={(2025, "T1"): 0.15})
    found = leverage.gap_against_others(games, "T1")
    assert found["low"] < 150 < found["high"] and found["p_value"] < 0.05
    assert found["high_batters"] == 640


def test_team_error_agrees_with_the_bootstrap():
    games = make_games(np.random.default_rng(3), teams=30)
    direct = leverage.team_gaps(games).filter(pl.col("team") == "T4")["error"].item()
    assert leverage.gap_against_others(games, "T4")["error"] == pytest.approx(direct, rel=0.1)


def test_spread_separates_real_differences_from_chance():
    rng = np.random.default_rng(4)
    seasons = range(2015, 2023)
    same = leverage.team_gaps(make_games(rng, 20, seasons))
    assert leverage.spread_beyond_chance(same)["chance_share"] > 0.8
    planted = {(s, f"T{t}"): (t % 2) * 0.2 for s in seasons for t in range(20)}
    games = make_games(rng, 20, seasons, gap=planted)
    result = leverage.spread_beyond_chance(leverage.team_gaps(games))
    assert result["real_sd"] == pytest.approx(100, abs=20) and result["p_value"] < 0.01
    assert leverage.repeats(games)["correlation"].min() > 0.5


def test_bands_use_the_registered_edges():
    rows = pl.DataFrame({"season": 2025, "team": "T", "gid": "G", "miss": [1.0, 2.0, 4.0, 8.0],
                         "leverage": [0.84, 0.85, 1.5, 2.0]})  # fmt: skip
    row = leverage.bands_by_game(rows).row(0, named=True)
    assert (row["high_sum"], row["high_n"], row["low_sum"], row["low_n"]) == (12.0, 2, 1.0, 1)
    assert leverage.bands_by_game(rows, top=2.0)["high_n"].item() == 1


def test_champions_who_are_always_best_stand_out():
    rows = [{"season": s, "value": float(v), "champion": v == 0}
            for s in range(2015, 2026) for v in range(10)]  # fmt: skip
    result = leverage.champions_test(pl.DataFrame(rows), 2_000)
    assert result["difference"] < result["chance_low"] and result["better_than_rest"] == 11
    middle = pl.DataFrame(rows).with_columns(
        champion=pl.col("value") == 4 + pl.col("season") % 2)
    assert leverage.champions_test(middle, 2_000)["p_value"] > 0.5


def test_holm_matches_a_worked_example():
    assert leverage.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
