"""Tests on made-up plate appearances."""

import zipfile
from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest
from test_decisions import HOME, play, raw

from pull_timing import features, results


def appearance(season, day, batter, pitcher, kind="out", woba=0.0, **changes):
    return {
        "gid": f"g{season}{day}", "pitteam": "B", "batteam": "A", "pa_number": 1,
        "date": date(season, 5, 1) + timedelta(days=day), "gametype": "regular", "site": "X",
        "batter": batter, "pitcher_batting": False, "season": season, "pitcher": pitcher,
        "relief": False, "home_batting": True, "throws": "R", "side": "R", "kind": kind,
        "woba": woba,
    } | changes  # fmt: skip


def league(seasons=(2016, 2017), days=4):
    """Every kind of result, spread evenly over ordinary players."""
    kinds = ["out"] * 5 + ["strikeout"] * 3 + ["walk", "hbp", "single", "double", "triple", "hr"]
    return [
        appearance(s, d, f"b{i}", f"p{i}", kind, 0.0 if kind in ("out", "strikeout") else 0.9,
                   side="RL"[i % 2], pa_number=i)
        for s in seasons for d in range(days) for i, kind in enumerate(kinds * 20)
    ]  # fmt: skip


def starters(name, season=2017, day=3):
    return pl.DataFrame({"season": [season], "date": [date(season, 5, 1) + timedelta(days=day)],
                         "player": [name], "role": [False]})  # fmt: skip


def rated(rows, name="ace", **when):
    games = features.starter_games(pl.DataFrame(rows))
    return features.rate_components(
        starters(name, **when), games, features.STARTER_SETTINGS, "starter"
    ).row(0, named=True)


def test_strikeout_pitcher_rates_high_on_strikeouts_only_from_earlier_dates():
    strikeouts = [appearance(2017, 1, "b", "ace", "strikeout", pa_number=i) for i in range(80)]
    later = [appearance(2017, 3, "b", "ace", "hr", 1.94, pa_number=i) for i in range(80)]
    before, after = rated(league() + strikeouts), rated(league() + strikeouts + later)
    assert before["starter_k"] > 0.5
    assert before["starter_hr"] < 0
    assert after["starter_hr"] == pytest.approx(before["starter_hr"])


def test_unknown_starter_is_average():
    assert rated(league(), "nobody")["starter_k"] == pytest.approx(0)


def test_facing_pitchers_at_bat_does_not_count():
    easy = [appearance(2017, 1, "p", "ace", "strikeout", pitcher_batting=True, pa_number=i)
            for i in range(80)]  # fmt: skip
    assert rated(league() + easy)["starter_k"] == pytest.approx(0)


def test_rates_at_zero_stay_finite():
    frame = pl.DataFrame({"r": [0.0, 1.0, 0.5]}).select(features.logit(pl.col("r")))
    assert np.isfinite(frame["r"].to_numpy()).all()


def test_split_is_positive_for_a_pitcher_hit_hard_by_his_own_hand():
    rows = [
        appearance(2017, 1, f"x{i}", "ace", "out", 0.9 if i % 2 == 0 else 0.0, side="RL"[i % 2],
                   pa_number=i)
        for i in range(400)
    ]  # fmt: skip
    evidence = features.split_evidence(pl.DataFrame(league() + rows), "pitcher")
    split = features.rate_splits(starters("ace"), evidence, 100.0)["split"].item()
    pulled_harder = features.rate_splits(starters("ace"), evidence, 5_000.0)["split"].item()
    same_day = features.rate_splits(starters("ace", day=1), evidence, 100.0)["split"].item()
    assert split > pulled_harder > 0
    assert same_day == 0


def test_tuning_returns_the_best_setting_first():
    frame = pl.DataFrame(league((2016, 2017, 2018)))
    evidence = features.split_evidence(frame, "batter")
    table = features.tune_splits(evidence, (100.0, 1e9), (1.0,))
    assert table["error"].is_sorted()
    tables = features.tune_components(features.batter_games(frame), (10.0, 1e6), (1.0,))
    assert set(tables) == set(features.COMPONENTS)


def test_park_uses_earlier_seasons_and_ignores_team_quality():
    def games(season, home_woba, road_woba):
        return [
            appearance(season, 1, f"b{i}", f"p{i}", woba=home_woba, pa_number=i)
            for i in range(3_000)
        ] + [
            appearance(season, 2, f"b{i}", f"p{i}", woba=road_woba, site="Y", home_batting=False,
                       pa_number=i)
            for i in range(3_000)
        ]  # fmt: skip

    parks = features.park_factors(pl.DataFrame(games(2016, 0.4, 0.3) + games(2017, 0.9, 0.3)),
                                  [2017])  # fmt: skip
    found = dict(parks.select("site", "park").rows())
    assert found["X"] == pytest.approx(0.1 * 3_000 / 6_000)
    assert parks["season"].to_list() == [2017] * parks.height


def test_levels_are_log_odds_against_an_out():
    level = features.kind_levels(pl.DataFrame(league())).tail(1)
    assert level["level_strikeout"].item() == pytest.approx(np.log(3 / 5))


def test_add_features_covers_starter_hitters_and_bullpen():
    batting = [appearance(2016, 1, "p9", "p1", pitcher_batting=True, pa_number=i)
               for i in range(9)]  # fmt: skip
    frame = pl.DataFrame(league() + batting)
    day = date(2017, 5, 4)
    decisions = pl.DataFrame({
        "season": [2017], "date": [day], "gid": ["g20173"], "pitteam": ["B"], "starter": ["p1"],
        "next_1": ["b1"], "next_2": ["p2"], "next_3": ["nobody"],
    })  # fmt: skip
    pen = pl.DataFrame({"gid": ["g20173"], "pitteam": ["B"], "date": [day], "season": [2017],
                        "pen_rating": [0.3]})  # fmt: skip
    row = features.add_features(decisions, frame, pen).row(0, named=True)
    assert row["pen_rating"] == 0.3
    assert (row["next_1_batter_is_pitcher"], row["next_2_batter_is_pitcher"]) == (False, True)
    assert row["next_3_batter_k"] == pytest.approx(0)
    assert None not in row.values()


@pytest.fixture
def archive(tmp_path):
    folder = tmp_path / "raw" / "retrosheet"
    folder.mkdir(parents=True)
    rows = [
        play(1, 1, "ace", bathand="B", pithand="L", bat_f="7", top_bot="1"),
        play(2, 2, "ace", "HR", hr=1, bathand="L", pithand="L", bat_f="7", top_bot="1"),
        play(3, 3, "arm", "IW", walk=1, iw=1, bathand="L", pithand="R", top_bot="1"),
        play(4, 4, "arm", "K", k=1, bathand="L", pithand="R", bat_f="1", top_bot="1"),
    ]
    with zipfile.ZipFile(folder / "2017csvs__pulled-2026-12-22.zip", "w") as file:
        file.writestr("2017plays.csv", raw(rows).write_csv())
        file.writestr("2017gameinfo.csv", "gid,site\nAAA201704030,X\n")
    return tmp_path


def test_results_record_hands_roles_and_kinds(archive):
    frame = results.load_results(archive, [2017]).sort("pa_number")
    assert frame["kind"].to_list() == ["out", "hr", "strikeout"]  # the free pass is left out
    assert frame["side"].to_list() == ["R", "L", "L"]
    assert frame["relief"].to_list() == [False, False, True]
    assert frame["pitcher_batting"].to_list() == [False, False, True]
    assert frame["batter"].to_list() == [HOME[0], HOME[1], HOME[3]]


def test_results_are_stored_and_reused(archive):
    first = results.load_results(archive, [2017])
    for file in (archive / "raw" / "retrosheet").iterdir():
        file.unlink()
    assert results.load_results(archive, [2017]).equals(first)
