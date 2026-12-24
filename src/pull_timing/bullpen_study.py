"""Relief plate appearances for the leverage study, with leverage bands and pre-game roles.

The rules come from docs/leverage-study/PREREG.md, which was committed before any result.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

from collections.abc import Iterable
from pathlib import Path

import polars as pl

from pull_timing import winexp
from pull_timing.plays import SIDE
from pull_timing.results import load_results

LOW_BELOW, HIGH_FROM, VERY_HIGH_FROM = 0.85, 1.5, 2.0
SAME_TEAM = {"ATH": "OAK"}
JAYS = "TOR"
STUDY_YEARS = (2025, 2026)


def band() -> pl.Expr:
    return (
        pl.when(pl.col("leverage") < LOW_BELOW).then(pl.lit("low"))
        .when(pl.col("leverage") < HIGH_FROM).then(pl.lit("medium"))
        .otherwise(pl.lit("high")).alias("band")
    )  # fmt: skip


def starter_roles(outings: pl.DataFrame) -> pl.DataFrame:
    """Whether each pitcher counted as a starter before each game he pitched in.

    outings has one row per pitcher per game: gid, date, season, pitcher and relief. More starts
    than relief outings on earlier dates this season makes a starter. A pitcher new this season is
    judged on last season, and one with no record is a reliever.
    """
    edge = pl.when("relief").then(-1).otherwise(1)
    daily = (
        outings.group_by("pitcher", "season", "date").agg(edge.sum().alias("edge"))
        .sort("pitcher", "date")
        .with_columns(
            (pl.col("edge").cum_sum() - pl.col("edge")).over("pitcher", "season").alias("so_far"),
            (pl.int_range(pl.len()) == 0).over("pitcher", "season").alias("first"),
        )
    )  # fmt: skip
    last = daily.group_by("pitcher", pl.col("season") + 1).agg(pl.col("edge").sum().alias("last"))
    return daily.join(last, on=["pitcher", "season"], how="left").select(
        "pitcher", "date",
        (pl.when("first").then(pl.col("last").fill_null(0)).otherwise("so_far") > 0)
        .alias("starter_role"),
    )  # fmt: skip


def position_players(results: pl.DataFrame) -> pl.DataFrame:
    """Hitters who pitched: no starts, and more trips to the plate than batters faced."""
    faced = results.group_by("season", "pitcher").agg(
        pl.len().alias("faced"), pl.col("relief").all().alias("never_started")
    )
    batted = results.group_by("season", pl.col("batter").alias("pitcher")).agg(
        pl.len().alias("batted")
    )
    return (
        faced.join(batted, on=["season", "pitcher"])
        .filter("never_started", pl.col("batted") > pl.col("faced"))
        .select("season", "pitcher")
    )


def relief_appearances(root: Path, years: Iterable[int]) -> pl.DataFrame:
    """Every relief plate appearance in the study, regular season and postseason.

    Includes starters in relief, marked by starter_role, so both versions can be shown.
    """
    years = list(years)
    results = load_results(root, range(min(years) - 1, max(years) + 1))
    roles = starter_roles(
        results.select("gid", "date", "season", "pitcher", "relief").unique()
    )
    table = winexp.load_table(root)
    states = pl.concat(
        winexp.add_leverage(winexp.load_state(root, year), table).select(
            *SIDE, "pa_number", "inning", "outs_pre", "state", "vis_home", "home_lead", "home_win",
            "leverage",
        )
        for year in years
    )  # fmt: skip
    return (
        results.filter("relief", ~pl.col("pitcher_batting"), pl.col("season").is_in(years))
        .join(position_players(results), on=["season", "pitcher"], how="anti")
        .join(roles, on=["pitcher", "date"], how="left")
        .join(states, on=[*SIDE, "pa_number"], how="inner")
        .with_columns(band(), pl.col("pitteam").replace(SAME_TEAM).alias("team"))
    )
