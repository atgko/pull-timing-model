"""Tests on a made-up game."""

from datetime import date

import polars as pl
import pytest
from test_decisions import play, raw

from pull_timing import reconcile

PLAYERS = [("ace", "Ace", "José"), ("arm", "Reliever Jr.", "Bo"), ("none", "Never", "Al")]


def tables(rows, home="OAK"):
    """Stand-in for read_table, with one game's plays and players. The home team pitches."""
    made = {
        "plays": raw([{**row, "gid": "OAK201704030", "date": "20170403", "pitteam": home,
                      "top_bot": "0"} for row in rows]),
        "allplayers": pl.DataFrame(PLAYERS, schema=["id", "last", "first"], orient="row"),
    }  # fmt: skip
    return lambda _root, _year, name: made[name]


ROWS = [
    play(1, 1, nump=3),
    play(2, 2, nump=2, pa=0, event="SB2"),  # runner steals after two pitches
    play(3, 2, nump=2),  # then two more
    play(4, 3, nump=0, event="IW", walk=1, iw=1),  # nothing thrown
    play(5, 4, pitcher="none", nump=0, pa=0, event="BK"),  # replaced before throwing
    play(6, 4, pitcher="arm", nump=2, pa=0, event="CS2"),  # inning ends on the bases
]


@pytest.fixture
def retro(monkeypatch):
    monkeypatch.setattr(reconcile, "read_table", tables(ROWS))


NAMES = {"1": "Ace, Jose", "2": "Reliever, Bo"}


def savant_pitches():
    plan = [
        ("1", 1, ["called_strike", "ball", "hit_into_play"], "single"),
        ("1", 2, ["called_strike", "ball", "swinging_strike", "hit_into_play"], "field_out"),
        ("1", 3, ["automatic_ball"] * 4, "intent_walk"),
        ("2", 4, ["ball", "ball"], "truncated_pa"),
    ]
    rows = [
        ("2017-04-03", "ATH", 77, "Top", pitcher, NAMES[pitcher], at_bat, number, description,
         event if number == len(pitches) else None)
        for pitcher, at_bat, pitches, event in plan
        for number, description in enumerate(pitches, 1)
    ]  # fmt: skip
    names = ["game_date", "home_team", "game_pk", "inning_topbot", "pitcher", "player_name",
             "at_bat_number", "pitch_number", "description", "events"]  # fmt: skip
    return pl.DataFrame(rows, schema=names, orient="row")


def test_retrosheet_counts_pitches_and_skips_unused_pitchers(retro):
    counts = reconcile.retrosheet_counts(None, 2017).sort("order")
    assert counts["pitches"].to_list() == [7, 2]
    assert counts["batters"].to_list() == [3, 0]


def test_savant_leaves_out_unthrown_pitches_and_cut_short_batters():
    counts = reconcile.savant_counts(savant_pitches()).sort("order")
    assert counts["pitches"].to_list() == [7, 2]
    assert counts["batters"].to_list() == [3, 0]


def test_sources_match_by_order_of_appearance(retro):
    table = reconcile.compare(
        reconcile.savant_counts(savant_pitches()), reconcile.retrosheet_counts(None, 2017)
    )
    assert table.height == 2
    assert table.filter(pl.col("pitches") != pl.col("pitches_retro")).is_empty()


def test_doubleheader_is_paired_by_pitchers_not_by_game_id():
    def games(key, first, second):
        rows = [("2017-04-03", "ATH", game, True, name, name, count, 1, 1, 1)
                for game, name, count in (first, second)]  # fmt: skip
        names = ["date", "home", key, "bottom", "pitcher", "name", "pitches", "batters", "first",
                 "order"]  # fmt: skip
        return pl.DataFrame(rows, schema=names, orient="row")

    table = reconcile.compare(
        games("game_pk", (1, "Late, Al", 50), (2, "Early, Ed", 90)),
        games("game", ("g1", "Ed Early", 90), ("g2", "Al Late", 50)),
    )
    assert table.height == 2
    assert (table["pitches"] == table["pitches_retro"]).all()


def test_command_reports_agreement(retro, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(reconcile, "data_dir", lambda: tmp_path)
    folder = tmp_path / "raw" / "savant" / "regular" / "2017"
    folder.mkdir(parents=True)
    savant_pitches().with_columns(pl.all().cast(pl.String)).write_parquet(
        folder / f"{date(2017, 4, 3)}__pulled-2026-12-22.parquet"
    )
    assert reconcile.main(["2017"]) == 0
    output = capsys.readouterr().out
    assert "matched: 2 of 2" in output
    assert "same pitch count: 100.00%" in output
    assert "same batters faced: 100.00%" in output


def test_moved_game_belongs_to_the_team_that_batted_last(monkeypatch):
    monkeypatch.setattr(reconcile, "read_table", tables(ROWS, home="MIA"))
    assert reconcile.retrosheet_counts(None, 2017)["home"].unique().to_list() == ["MIA"]
