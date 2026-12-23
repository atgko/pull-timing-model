"""How much does a starter's form vary from day to day, beyond his ratings?

If managers can see form that the model cannot, the model calls them early. This measures how
big that hidden part could be. Early batters (1 to 8) are compared with later ones (11 to 18) in
the same start. Few starters are gone by then, so managers' choices barely matter.

Whatever the two halves share is form, plus two things that are not form: ratings that are off
for weeks at a time, and conditions both starters share. Each is measured separately.

If managers act on form, this comes out a little low, because hittable starters leave sooner.

Uses 2015 to 2022 only, and shows no pull timing.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence

import numpy as np
import polars as pl

from pull_timing import baselines, features, outcome
from pull_timing.config import data_dir
from pull_timing.plays import SIDE
from pull_timing.results import load_results

EARLY, LATE = (1, 8), (11, 18)  # a gap keeps one rally from counting in both halves
DAY_SHRINKAGE = 240.0  # average batters mixed in with the day so far
START = [*SIDE, "season", "date", "pitcher"]


def starter_rows(results: pl.DataFrame, first: int) -> pl.DataFrame:
    """Every batter each starter faced from a season on, ready for the model."""
    faced = (
        results.filter(~pl.col("relief"), pl.col("season") >= first)
        .filter(pl.col("gametype") == "regular")
        .sort(*SIDE, "pa_number")
        .with_columns((pl.int_range(pl.len()).over(SIDE) + 1).alias("batter_number"))
    )
    who = {name: faced.select("season", "date", pl.col(name).alias("player")).unique()
           for name in ("pitcher", "batter")}  # fmt: skip
    rated = features.rate_components(
        who["pitcher"].with_columns(pl.lit(False).alias("role")), features.pitcher_games(results),
        features.STARTER_SETTINGS, "starter",
    )  # fmt: skip
    evidence = features.split_evidence(results, "pitcher")
    pitchers = features.rate_splits(rated, evidence, features.SPLIT_SHRINKAGE["starter"])
    pitchers = pitchers.drop("role", "season").rename(
        {"player": "pitcher", "split": "starter_split"}
    )
    hitters = features.rate_hitters(who["batter"], results).rename({"player": "batter"})
    return (
        baselines.add_park(faced, results)
        .join(pitchers, on=["date", "pitcher"], how="left")
        .join(hitters, on=["date", "batter"], how="left")
        .join(features.kind_levels(results), on="date", how="left")
        .with_columns(
            pl.col("throws").alias("starter_hand"),
            pl.col("side").alias("bats"),
            (pl.col("lp") - 1).alias("slot"),
            pl.col("home_batting").cast(pl.Float64),
            pl.col("batter_is_pitcher").cast(pl.Float64).alias("pitcher_batting"),
            pl.lit(0.0).alias("third_time"),
            # Batters faced stands in for the pitch count, which the results do not hold.
            (outcome.USUAL_PITCHES + 10.0 * pl.col("batter_number")).alias("pitches_then"),
            pl.lit(0).alias("step"),
        )
    )


def add_day(rows: pl.DataFrame, faced: pl.DataFrame, model: outcome.Model) -> pl.DataFrame:
    """Add the starter's surprise per batter before each decision point, pulled toward zero."""
    surprise = faced["woba"].to_numpy() - outcome.predict(faced, model) @ outcome.WEIGHTS
    so_far = pl.col("surprise").cum_sum().over(SIDE, order_by="pa_number")
    before = faced.select(
        *SIDE, (pl.col("pa_number") + 1).alias("pa_number"),
        day=pl.Series("surprise", surprise), number="batter_number",
    ).rename({"day": "surprise"}).select(
        *SIDE, "pa_number", (so_far / (pl.col("number") + DAY_SHRINKAGE)).alias("day")
    )  # fmt: skip
    joined = rows.join(before, on=[*SIDE, "pa_number"], how="left", maintain_order="left")
    return joined.with_columns(pl.col("day").fill_null(0.0))


def halves(rows: pl.DataFrame, model: outcome.Model) -> pl.DataFrame:
    """Surprises in each part of a start, in wOBA: an early average and a late total.

    The late part must stay a total. Starters are often pulled right after bad results, so an
    average over the batters they did face leans high, most of all for those already struggling.
    That alone makes the two parts look related.
    """
    surprise = rows["woba"].to_numpy() - outcome.predict(rows, model) @ outcome.WEIGHTS
    early, late = (pl.col("batter_number").is_between(*part) for part in (EARLY, LATE))
    starts = (
        rows.select(*START, "batter_number", pl.Series("surprise", surprise))
        .group_by(START)
        .agg(
            pl.col("surprise").filter(early).mean().alias("early"),
            early.sum().alias("early_n"),
            pl.col("surprise").filter(late).sum().alias("late"),
            late.sum().cast(pl.Int64).alias("late_n"),
        )
        .filter(pl.col("early_n") == EARLY[1])
    )
    usual = pl.col("late").sum() / pl.col("late_n").sum()
    return starts.with_columns(
        pl.col("early") - pl.col("early").mean(), pl.col("late") - usual * pl.col("late_n")
    ).sort("date", "gid", "pitteam")


def shared_parts(starts: pl.DataFrame) -> dict[str, pl.DataFrame]:
    """Early against late for three pairings: one row per pair, with a product and a count.

    same day: both from one start. next start: late comes from his next start that season.
    other starter: late comes from the opposing starter in the same game.
    """
    following = starts.with_columns(
        pl.col("late", "late_n").shift(-1).over("pitcher", "season", order_by=["date", "gid"])
    ).drop_nulls("late")
    rivals = starts.drop("late", "late_n").join(
        starts.select("gid", "late", "late_n", rival="pitteam"), on="gid"
    ).filter(pl.col("rival") != pl.col("pitteam"))  # fmt: skip
    pairs = {"same day": starts, "next start": following, "other starter": rivals}
    return {
        name: pair.select("pitcher", "late_n", product=pl.col("early") * pl.col("late"))
        for name, pair in pairs.items()
    }


def shared_variance(pairs: pl.DataFrame) -> tuple[float, float]:
    """Variance the two parts share, with a standard error clustered by pitcher."""
    count = pairs["late_n"].sum()
    best = pairs["product"].sum() / count
    left = pairs["product"].to_numpy() - best * pairs["late_n"].to_numpy()
    totals = baselines.cluster_sum(left[:, None], baselines.codes(pairs["pitcher"]))
    return best, float(np.sqrt((totals**2).sum())) / count


def points(variance: float) -> float:
    """Standard deviation in wOBA points, negative if the variance came out below zero."""
    return float(np.sign(variance) * np.sqrt(abs(variance))) * baselines.POINTS


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure how much a starter's form varies.")
    parser.parse_args(argv)
    first, last = baselines.TRAIN_YEARS
    results = load_results(data_dir(), range(baselines.HISTORY_YEAR, last + 1))
    rows = starter_rows(results, first)
    early_rows = rows.filter(pl.col("batter_number") <= LATE[1])
    rows, model = early_rows, outcome.fit(early_rows, outcome.VERSIONS[outcome.CHOSEN])
    for name, pairs in shared_parts(halves(rows, model)).items():
        best, error = shared_variance(pairs)
        low, high = best - 1.96 * error, best + 1.96 * error
        print(f"{name:<14} {pairs.height:,} pairs, shared spread {points(best):+.0f} points "
              f"({points(low):+.0f} to {points(high):+.0f})")  # fmt: skip
    return 0
