"""Tests on made-up outings."""

from datetime import date, timedelta

import polars as pl
import pytest

from pull_timing import relievers

OPENING = date(2017, 4, 3)


def outing(day, pitcher, pitches=15, woba=0.3, n=4, relief=True, team="BBB", season=2017, number=0):
    when = date(season, 4, 3) + timedelta(days=day)
    return {
        "gid": f"AAA{when:%Y%m%d}{number}", "date": when, "season": season, "pitteam": team,
        "pitcher": pitcher, "order": 2 if relief else 1, "relief": relief, "pitches": pitches,
        "woba_sum": woba * n, "n": float(n),
    }  # fmt: skip


def frame(*rows):
    return pl.DataFrame(list(rows))


def crowd(*seasons, days=10):
    """Average relievers, with an earlier season so the league level never looks ahead."""
    return [
        outing(d, f"c{d}{i}", n=50, team="CCC", season=season)
        for season in seasons or (2016, 2017) for d in range(days) for i in range(5)
    ]  # fmt: skip


def rating(outings, pitcher="arm", day=9, season=2017):
    target = pl.DataFrame({"pitcher": [pitcher], "date": [date(season, 4, 3) + timedelta(days=day)],
                           "season": [season]})  # fmt: skip
    return relievers.rate(target, outings)["rating"].item()


def test_unknown_reliever_is_average():
    assert rating(frame(*crowd()), "nobody") == pytest.approx(0.3, abs=1e-6)


def test_rating_moves_part_way_toward_results():
    outings = frame(*crowd(), outing(1, "arm", woba=0.0, n=30))
    expected = 0.3 * relievers.SHRINKAGE / (relievers.SHRINKAGE + 30)
    assert rating(outings) == pytest.approx(expected, abs=0.003)


def test_rating_ignores_the_same_day_and_later():
    before = frame(*crowd(), outing(1, "arm", woba=0.1, n=50))
    after = frame(*crowd(), outing(1, "arm", woba=0.1, n=50), outing(9, "arm", woba=1.9, n=50))
    assert rating(before) == pytest.approx(rating(after))


def test_older_seasons_count_less():
    rows = crowd()
    recent = frame(*rows, outing(1, "arm", woba=0.0, n=100))
    old = frame(*rows, outing(1, "arm", woba=0.0, n=100, season=2016))
    assert rating(recent) < rating(old) < 0.3


def test_starting_is_judged_against_starters():
    starters = [outing(d, f"s{d}", n=100, woba=0.4, relief=False) for d in range(8)]
    outings = frame(*crowd(), *starters, outing(8, "arm", woba=0.4, n=300, relief=False))
    assert rating(outings) == pytest.approx(0.3, abs=0.02)


def pool_on(day, *rows):
    today = outing(day, "today", relief=False)
    pool = relievers.bullpen_pool(frame(*rows, today))
    return pool.filter(pl.col("gid") == today["gid"]).sort("pitcher")


def test_rest_rules():
    pool = pool_on(
        5,
        outing(4, "fresh", 20), outing(4, "long", 21),
        outing(3, "twice", 5), outing(4, "twice", 5),
        outing(2, "heavy", 36), outing(1, "older", 60),
    )  # fmt: skip
    assert dict(pool.select("pitcher", "rested").rows()) == {
        "fresh": True, "long": False, "twice": False, "heavy": False, "older": True,
    }  # fmt: skip


def test_pool_leaves_out_starters_other_teams_and_long_absences():
    pool = pool_on(
        9,
        outing(8, "starter", relief=False), outing(1, "gone"), outing(8, "other", team="CCC"),
        outing(5, "traded"), outing(7, "traded", team="CCC"), outing(6, "arm"),
    )  # fmt: skip
    assert pool["pitcher"].to_list() == ["arm"]


def test_first_game_of_doubleheader_counts_as_recent_work():
    rows = frame(outing(1, "arm", 30, number=1), outing(1, "today", relief=False, number=2))
    pool = relievers.bullpen_pool(rows).filter(pl.col("gid").str.ends_with("2"))
    assert pool["rested"].to_list() == [False]


def test_summary_assumes_average_when_nobody_is_rested():
    games = pl.DataFrame({"gid": ["g1", "g2"], "pitteam": ["B", "B"], "level": [0.3, 0.3]})
    pool = pl.DataFrame({
        "gid": ["g1"] * 3, "pitteam": ["B"] * 3, "rested": [True, True, False],
        "rating": [0.28, 0.32, 0.1],
    })  # fmt: skip
    result = relievers.summarise(pool, games).sort("gid")
    assert result["pen_rating"].to_list() == pytest.approx([0.30, 0.30])
    assert result["pen_best"].to_list() == [0.28, None]
    assert result["pen_rating_assumed"].to_list() == [False, True]


@pytest.fixture
def fake_seasons(monkeypatch, tmp_path):
    monkeypatch.setattr(relievers, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(relievers, "load_outings", lambda _, year: frame(*crowd(year)))
    return tmp_path


def test_command_writes_pool_and_games(fake_seasons, capsys):
    assert relievers.main(["--first", "2016", "--last", "2017"]) == 0
    assert "20 team games" in capsys.readouterr().out
    assert (fake_seasons / "processed" / "bullpen" / "games.parquet").exists()


def test_tuning_never_loads_seasons_after_2022(fake_seasons, monkeypatch):
    asked = []
    monkeypatch.setattr(
        relievers, "load_outings", lambda _, year: asked.append(year) or frame(*crowd(year))
    )
    monkeypatch.setattr(relievers, "tune", lambda *_: "table")
    assert relievers.main(["--first", "2020", "--tune"]) == 0
    assert asked == [2020, 2021, 2022]


def test_loading_credits_results_to_the_pitcher_who_finished(monkeypatch):
    from test_decisions import play, raw

    rows = [play(n, n, pitcher="ace" if n < 4 else "arm") for n in range(1, 6)]
    monkeypatch.setattr(relievers, "read_table", lambda *_: raw(rows))
    loaded = relievers.load_outings(None, 2017).sort("order")
    assert loaded["pitcher"].to_list() == ["ace", "arm"]
    assert loaded["relief"].to_list() == [False, True]
    assert loaded["n"].to_list() == [3.0, 2.0]


def test_tuning_prefers_trusting_a_reliever_who_is_consistently_good():
    rows = [outing(d, "arm", woba=0.0, n=20) for d in range(10)]
    table = relievers.tune(frame(*crowd(), *rows), (10, 10_000), (1.0,))
    assert table["shrinkage"].to_list() == [10, 10_000]
