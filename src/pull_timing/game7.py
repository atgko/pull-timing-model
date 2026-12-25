"""Win chance at each pitching change in Game 7 of the 2025 World Series. Description only.

The chances are for two equal teams, given the inning, score, outs and runners.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import polars as pl

from pull_timing.plays import SIDE

GAME = "TOR202511010"


def names(players: pl.DataFrame) -> pl.DataFrame:
    return players.unique("id").select(
        "id", pl.concat_str("first", "last", separator=" ").alias("name"))


def play_by_play(plays: pl.DataFrame, players: pl.DataFrame, game: str) -> pl.DataFrame:
    """Every plate appearance in order, with the home team's win chance before and after."""
    who = names(players)
    order = ["inning", "vis_home", "pa_number"]
    rows = plays.filter(pl.col("gid") == game).sort(order)
    won = (pl.col("wteam") == pl.col("hometeam")).cast(pl.Float64)
    return (
        rows.with_columns(
            pl.int_range(1, pl.len() + 1).alias("play"),
            pl.col("home_win").shift(-1).fill_null(won).alias("home_win_after"),
            (pl.col("pitcher") != pl.col("pitcher").shift(1).over(SIDE)).fill_null(False)
            .alias("new_pitcher"),
            pl.when(pl.col("vis_home") == 0).then(pl.lit("top")).otherwise(pl.lit("bottom"))
            .alias("half"),
        )
        .with_columns((pl.col("home_win_after") - pl.col("home_win")).alias("change"))
        .join(who.rename({"id": "pitcher", "name": "pitcher_name"}), on="pitcher", how="left")
        .join(who.rename({"id": "batter", "name": "batter_name"}), on="batter", how="left")
        .sort("play")
        .select("play", "inning", "half", "outs_pre", "on_1", "on_2", "on_3", "score_v", "score_h",
                "pitteam", "pitcher_name", "batter_name", "new_pitcher", "out_kind", "out_runs",
                "leverage", "home_win", "home_win_after", "change")
    )  # fmt: skip


def outings(plays: pl.DataFrame, players: pl.DataFrame, team: str, season: int) -> pl.DataFrame:
    """Each relief outing for one team's postseason: when he came in, and what followed."""
    rows = plays.filter("relief", pl.col("team") == team, pl.col("season") == season)
    return (
        rows.group_by("date", "gametype", "batteam", "gid", "pitcher", maintain_order=True)
        .agg(pl.col("inning").first(), pl.col("outs_pre").first(), pl.col("lead").first(),
             pl.col("out_finished").sum().alias("batters"), pl.col("out_runs").sum().alias("runs"),
             (pl.col("out_kind") == "hr").sum().alias("homers"),
             pl.col("lost").any().alias("lost_lead"), pl.col("won").first())
        .join(names(players).rename({"id": "pitcher"}), on="pitcher", how="left")
        .sort("date", "inning", maintain_order=True)
    )  # fmt: skip
