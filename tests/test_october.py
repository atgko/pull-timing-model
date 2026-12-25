"""Tests on made-up postseason games."""

import numpy as np
import polars as pl
import pytest

from pull_timing import game7, october


def batter(number, pitcher, home_lead, runs=0, home_fields=True, **more):
    return {"gid": "HOM202510010", "pitteam": "HOM" if home_fields else "VIS", "pa_number": number,
            "pitcher": pitcher, "vis_home": 0 if home_fields else 1, "home_lead": home_lead,
            "home_win": 0.8, "out_runs": runs, "wteam": "HOM", "hometeam": "HOM"} | more  # fmt: skip


def test_leads_seen_from_the_fielding_side():
    plays = october.add_leads(pl.DataFrame([
        batter(1, "s", 1), batter(2, "r1", 2, runs=1), batter(3, "r1", 1, runs=1),
        batter(4, "r2", 0), batter(1, "v", 2, home_fields=False),
    ]))  # fmt: skip
    home = plays.filter(pl.col("team") == "HOM")
    assert home["relief"].to_list() == [False, True, True, True]
    assert home["relievers"].to_list() == [0, 1, 1, 2]
    assert home["lost"].to_list() == [False, False, True, False]
    away = plays.filter(pl.col("team") == "VIS").row(0, named=True)
    assert away["lead"] == -2 and away["win_chance"] == pytest.approx(0.2) and not away["won"]


def games(losses_ahead):
    """Rows of season, team, and (losses, losses that began ahead)."""
    rows = []
    for (season, team), (lost, ahead) in losses_ahead.items():
        rows += [{"season": season, "team": team, "won": 0, "led": i < ahead} for i in range(lost)]
    return pl.DataFrame(rows)


def test_losses_from_ahead_uses_other_teams_for_the_rate():
    table = games({(2025, "TOR"): (2, 2), **{(2024, f"T{i}"): (2, 1) for i in range(20)}})
    found = october.losses_from_ahead(table, 2025, "TOR")
    assert found["rate"] == 0.5 and found["other_losses"] == 40
    assert found["chance_of_this_many"] == pytest.approx(0.25)
    assert found["p_value"] == pytest.approx(0.5)


def test_expected_chance_ignores_the_teams_own_results():
    rng = np.random.default_rng(1)
    n = 3_000
    x = rng.normal(0, 1, n)
    rows = pl.DataFrame({"season": 2025, "team": [f"T{i % 6}" for i in range(n)], "x": x,
                         "gid": [f"G{i % 600}" for i in range(n)],
                         "hit": rng.random(n) < 1 / (1 + np.exp(-x))})  # fmt: skip
    fitted = october.expect(rows, "hit", ["x"])
    own = pl.col("team") == "T0"
    flipped = october.expect(rows.with_columns(pl.col("hit") ^ own), "hit", ["x"])
    assert np.allclose(fitted.filter(own)["chance"], flipped.filter(own)["chance"])


def test_ranges_hold_the_truth_for_most_teams():
    """A 95% range should miss now and then, so count over many teams instead of trusting one."""
    rng = np.random.default_rng(1)
    teams, per_team = 40, 200
    n = teams * per_team
    rows = pl.DataFrame({
        "season": 2025, "team": np.repeat([f"T{i}" for i in range(teams)], per_team),
        "gid": [f"G{i // 5}" for i in range(n)], "chance": 0.3, "hit": rng.random(n) < 0.3,
    })  # fmt: skip
    found = [october.one_team(rows, "hit", 2025, f"T{i}") for i in range(teams)]
    assert sum(f["low"] <= 1 <= f["high"] for f in found) >= 0.85 * teams
    assert np.mean([f["ratio"] for f in found]) == pytest.approx(1, abs=0.05)
    assert found[0]["teams_compared"] == teams


def test_champion_is_the_winner_of_the_last_game():
    rows = pl.DataFrame({"season": 2025, "team": ["A", "B", "A", "B", "C"], "won": [1, 0, 0, 1, 0],
                         "date": [1, 1, 2, 2, 0],
                         "gametype": ["worldseries"] * 4 + ["lcs"]})  # fmt: skip
    found = october.playoff_teams(rows)
    assert dict(found.select("team", "champion").rows()) == {"A": False, "B": True, "C": False}


def test_game_chart_ends_at_the_result_and_marks_changes():
    row = {"inning": 9, "outs_pre": 0, "on_1": False, "on_2": False, "on_3": False, "score_v": 0,
           "score_h": 1, "out_kind": "out", "leverage": 1.0, "batter": "b"}  # fmt: skip
    plays = pl.DataFrame([
        batter(1, "p1", 1, **row), batter(2, "p2", 1, **row | {"home_win": 0.9}),
    ])  # fmt: skip
    players = pl.DataFrame({"id": ["p1", "p2", "b"], "first": ["A", "B", "C"],
                            "last": ["X", "Y", "Z"]})  # fmt: skip
    chart = game7.play_by_play(plays, players, "HOM202510010")
    assert chart["new_pitcher"].to_list() == [False, True]
    assert chart["home_win_after"].to_list() == [0.9, 1.0]
    assert chart["pitcher_name"].to_list() == ["A X", "B Y"]


def test_chances_to_lose_separates_one_team():
    rows = pl.DataFrame({"season": 2025, "team": ["TOR", "TOR", "TOR", "A", "A"],
                         "won": [0, 1, 0, 0, 1], "led": [True, True, False, False, True]})  # fmt: skip
    found = october.chances_to_lose(rows, 2025, "TOR")
    assert found.rows() == [("others", 2, 1, 0, 1), ("TOR", 3, 2, 1, 2)]


def test_turning_points_include_lost_leads_and_the_tie_breaker():
    lost = {"wteam": "VIS", "season": 2025, "date": 1, "batteam": "VIS", "inning": 9, "outs_pre": 0,
            "batter": "b", "out_kind": "hr"}  # fmt: skip
    plays = october.add_leads(pl.DataFrame([
        batter(1, "s", 1, **lost), batter(2, "r", 1, **lost), batter(3, "r", 1, runs=1, **lost),
        batter(4, "r", 0, **lost), batter(5, "q", 0, runs=1, **lost),
        batter(6, "q", -1, runs=1, **lost),
    ]))  # fmt: skip
    names = pl.DataFrame({"id": ["r", "q", "b"], "name": ["R", "Q", "B"]})
    found = october.turning_points(plays, names, 2025, "HOM")
    assert found.select("pitcher_name", "lost").rows() == [("R", True), ("Q", False)]
