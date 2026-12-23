"""What the average rested reliever would be expected to do against the same hitters.

Uses the same kind of model as the starter, fitted on the first three batters of relief outings.
Columns keep the names starter_k, starter_hand and so on, because the model's inputs are the same.
Here they describe the reliever.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import polars as pl

from pull_timing import features, outcome
from pull_timing.baselines import Array, add_park
from pull_timing.decisions import WINDOW
from pull_timing.plays import SIDE

HANDS = ("L", "R")
OUTING = [*SIDE, "pitcher"]
PROFILE = [*outcome.STARTER_COLUMNS, "starter_split"]
PEN = [*[f"pen_{name}" for name in PROFILE], "pen_left_share"]
# With nobody known to be rested, assume average relievers in the usual mix of hands, 2015 to 2022.
USUAL_LEFT_SHARE = 0.27


def rate_relievers(targets: pl.DataFrame, results: pl.DataFrame) -> pl.DataFrame:
    """Rate each reliever in rows of season, date and player."""
    rated = features.rate_components(
        targets.with_columns(pl.lit(True).alias("role")), features.pitcher_games(results),
        features.RELIEVER_SETTINGS, "starter",
    )  # fmt: skip
    evidence = features.split_evidence(results, "pitcher")
    return (
        features.rate_splits(rated, evidence, features.SPLIT_SHRINKAGE["starter"])
        .rename({"split": "starter_split"})
        .drop("role", "season")
    )


def relief_rows(results: pl.DataFrame, first: int) -> pl.DataFrame:
    """The first three batters of every relief outing from a season on, ready for the model."""
    faced = (
        results.filter(pl.col("relief"), pl.col("season") >= first)
        .filter(pl.col("gametype") == "regular")
        .sort(*SIDE, "pa_number")
        .filter(pl.int_range(pl.len()).over(OUTING) < WINDOW)
    )
    who = {name: faced.select("season", "date", pl.col(name).alias("player")).unique()
           for name in ("pitcher", "batter")}  # fmt: skip
    pitchers = rate_relievers(who["pitcher"], results).rename({"player": "pitcher"})
    hitters = features.rate_hitters(who["batter"], results).rename({"player": "batter"})
    return (
        add_park(faced, results)
        .join(pitchers, on=["date", "pitcher"], how="left")
        .join(hitters, on=["date", "batter"], how="left")
        .join(features.kind_levels(results, relief=True), on="date", how="left")
        .with_columns(
            pl.col("throws").alias("starter_hand"),
            pl.col("side").alias("bats"),
            pl.col("woba").alias("actual"),
            (pl.col("lp") - 1).alias("slot"),
            pl.col("home_batting").cast(pl.Float64),
            pl.col("batter_is_pitcher").cast(pl.Float64).alias("pitcher_batting"),
            pl.lit(0).alias("step"),
        )
        .with_columns(**fresh())
    )


def fresh() -> dict[str, pl.Expr]:
    """A reliever has no pitch count and has not been seen yet."""
    return {"third_time": pl.lit(0.0), "pitches_then": pl.lit(outcome.USUAL_PITCHES)}


def pen_profile(pool: pl.DataFrame, results: pl.DataFrame) -> pl.DataFrame:
    """Average ratings of the rested relievers of each hand, and how many there are."""
    rested = pool.filter("rested")
    throws = results.group_by("pitcher").agg(pl.col("throws").last())
    rated = rate_relievers(
        rested.select("season", "date", pl.col("pitcher").alias("player")).unique(), results
    ).rename({"player": "pitcher"})
    return (
        rested.select(*SIDE, "date", "pitcher")
        .join(rated, on=["date", "pitcher"])
        .join(throws, on="pitcher")
        .group_by(*SIDE, "throws")
        .agg(pl.col(PROFILE).mean(), pl.len().alias("arms"))
    )


def add_pen(frame: pl.DataFrame, profile: pl.DataFrame) -> pl.DataFrame:
    """Add the average rested reliever's ratings and the share of rested arms that are left-handed.

    Teams with nobody known to be rested get an average pen.
    """
    arms = pl.col("arms").cast(pl.Float64)
    pens = profile.group_by(SIDE).agg(
        *[((pl.col(name) * arms).sum() / arms.sum()).alias(pen)
          for name, pen in zip(PROFILE, PEN[:-1], strict=True)],
        (arms.filter(pl.col("throws") == "L").sum() / arms.sum()).alias(PEN[-1]),
    )  # fmt: skip
    return frame.join(pens, on=SIDE, how="left", maintain_order="left").with_columns(
        pl.col(PEN[:-1]).fill_null(0.0), pl.col(PEN[-1]).fill_null(USUAL_LEFT_SHARE)
    )


def expected_relief(rows: pl.DataFrame, profile: pl.DataFrame, levels: pl.DataFrame,
                    model: outcome.Model) -> Array:  # fmt: skip
    """Expected wOBA of the average rested reliever against the hitter in each row.

    levels is the relievers' league level by date, from features.kind_levels.
    """
    total = 0.0
    counts = profile.group_by(SIDE).agg(pl.col("arms").sum().alias("all_arms"))
    for hand in HANDS:
        usual = USUAL_LEFT_SHARE if hand == "L" else 1 - USUAL_LEFT_SHARE
        side = profile.filter(pl.col("throws") == hand).drop("throws")
        facing = (
            rows.drop(*PROFILE, *outcome.LEVELS)
            .join(levels, on="date", how="left", maintain_order="left")
            .join(side, on=SIDE, how="left", maintain_order="left")
            .join(counts, on=SIDE, how="left", maintain_order="left")
            .with_columns(
                pl.col(PROFILE).fill_null(0.0),
                pl.lit(hand).alias("starter_hand"),
                pl.when(pl.col("all_arms").is_null()).then(usual)
                .otherwise(pl.col("arms").fill_null(0) / pl.col("all_arms")).alias("share"),
                **fresh(),
            )
        )  # fmt: skip
        woba = outcome.predict(facing, model) @ outcome.WEIGHTS
        total = total + facing["share"].to_numpy() * woba
    return total
