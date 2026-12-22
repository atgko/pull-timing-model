"""Tests on a made-up game."""

from datetime import date

import polars as pl
import pytest

from pull_timing import reconcile

RETRO_COLUMNS = ["row_idx", "GAME_ID", "DATE", "YEAR", "INNING", "BAT_HOME_IND", "PIT_ID",
                 "PIT_NAME", "PA_IND", "PITCH_SEQ_TX"]  # fmt: skip


@pytest.fixture
def retro_csv(tmp_path):
    game = ("OAK201704030", "2017-04-03", 2017, 1, 0)
    rows = [
        (1, *game, "a", "Ace", "TRUE", "CBX"),
        (2, *game, "a", "Ace", "FALSE", "C1B"),  # runner steals after two pitches
        (3, *game, "a", "Ace", "TRUE", "C1B.SX"),  # the same two pitches, then two more
        (4, *game, "a", "Ace", "TRUE", "VVVV"),  # intentional walk with nothing thrown
        (5, *game, "b", "Reliever", "FALSE", "BB"),  # inning ends with a caught stealing
    ]
    path = tmp_path / "retro.csv"
    pl.DataFrame(rows, schema=RETRO_COLUMNS, orient="row").write_csv(path)
    return path


def savant_pitches():
    plan = [
        ("1", 1, ["called_strike", "ball", "hit_into_play"], "single"),
        ("1", 2, ["called_strike", "ball", "swinging_strike", "hit_into_play"], "field_out"),
        ("1", 3, ["automatic_ball"] * 4, "intent_walk"),
        ("2", 4, ["ball", "ball"], None),
    ]
    rows = [
        ("2017-04-03", "ATH", 77, "Top", pitcher, pitcher, at_bat, number, description,
         event if number == len(pitches) else None)
        for pitcher, at_bat, pitches, event in plan
        for number, description in enumerate(pitches, 1)
    ]  # fmt: skip
    names = ["game_date", "home_team", "game_pk", "inning_topbot", "pitcher", "player_name",
             "at_bat_number", "pitch_number", "description", "events"]  # fmt: skip
    return pl.DataFrame(rows, schema=names, orient="row")


def test_retrosheet_counts_repeated_pitches_once(retro_csv):
    counts = reconcile.retrosheet_counts(retro_csv, 2017).sort("order")
    assert counts["pitches"].to_list() == [7, 2]
    assert counts["batters"].to_list() == [3, 0]


def test_savant_leaves_out_pitches_nobody_threw():
    counts = reconcile.savant_counts(savant_pitches()).sort("order")
    assert counts["pitches"].to_list() == [7, 2]
    assert counts["batters"].to_list() == [3, 0]


def test_sources_match_by_order_of_appearance(retro_csv):
    table = reconcile.compare(
        reconcile.savant_counts(savant_pitches()), reconcile.retrosheet_counts(retro_csv, 2017)
    )
    assert table.height == 2
    assert table.filter(pl.col("pitches") != pl.col("pitches_retro")).is_empty()


def test_doubleheader_games_are_kept_apart():
    second = savant_pitches().with_columns(pl.lit(78, pl.Int64).alias("game_pk"))
    counts = reconcile.savant_counts(pl.concat([savant_pitches(), second]))
    assert sorted(counts["game_number"].to_list()) == [1, 1, 2, 2]


def test_command_reports_agreement(retro_csv, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(reconcile, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(reconcile, "CSV", retro_csv.name)
    folder = tmp_path / "raw" / "savant" / "regular" / "2017"
    folder.mkdir(parents=True)
    savant_pitches().with_columns(pl.all().cast(pl.String)).write_parquet(
        folder / f"{date(2017, 4, 3)}__pulled-2026-12-22.parquet"
    )
    assert reconcile.main(["2017"]) == 0
    output = capsys.readouterr().out
    assert "matched: 2 of 2" in output
    assert "same pitch count: 100.00%" in output
