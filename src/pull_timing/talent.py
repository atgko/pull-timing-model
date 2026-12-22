"""Rate players from earlier dates only, pulled toward average when there is little evidence.

Results are compared with the average for the player's role that day (starting or relieving,
hitter or pitcher at bat), so changing roles does not distort a rating.
"""

from collections.abc import Sequence
from itertools import product

import polars as pl

LEAGUE_WEIGHT = 5_000.0  # plate appearances of last season's average mixed into this season's
TUNING_YEARS = (2016, 2022)


def league_level(results: pl.DataFrame) -> pl.DataFrame:
    """Average wOBA by role before each date, starting from last season's average.

    results has one row per player per game: player, role, season, date, woba_sum and n.
    """
    keys = ["season", "role"]
    totals = results.group_by(keys).agg((pl.col("woba_sum").sum() / pl.col("n").sum()).alias("own"))
    last = totals.select(pl.col("season") + 1, "role", pl.col("own").alias("last_level"))
    daily = (
        results.group_by(*keys, "date")
        .agg(pl.col("woba_sum", "n").sum())
        .sort("date")
        .join(last, on=keys, how="left")
        .join(totals, on=keys)
        # Used only when a role was absent the season before: the first season, which supplies
        # history, and pitchers at bat after the 2020 designated hitter.
        .with_columns(pl.coalesce("last_level", "own").alias("start"))
        .sort("date")
    )
    seen_sum = pl.col("woba_sum").cum_sum().over(keys) - pl.col("woba_sum")
    seen_n = pl.col("n").cum_sum().over(keys) - pl.col("n")
    return daily.select(
        *keys, "date",
        ((seen_sum + LEAGUE_WEIGHT * pl.col("start")) / (seen_n + LEAGUE_WEIGHT)).alias("level"),
    )  # fmt: skip


def evidence(results: pl.DataFrame, decay: float) -> pl.DataFrame:
    """Each player's running evidence after every date: weight and gap from average."""
    first = results["season"].min()
    fade = decay ** (pl.col("season") - first)  # dividing by this lets one running total do it
    daily = (
        results.join(league_level(results), on=["season", "role", "date"])
        .with_columns((pl.col("woba_sum") - pl.col("n") * pl.col("level")).alias("gap"))
        .group_by("player", "season", "date")
        .agg(pl.col("gap", "n").sum())
        .sort("date")
    )
    return daily.select(
        "player", "date",
        (pl.col("gap") / fade).cum_sum().over("player").alias("gap_total"),
        (pl.col("n") / fade).cum_sum().over("player").alias("n_total"),
    )  # fmt: skip


def rate(targets: pl.DataFrame, results: pl.DataFrame, shrinkage: float, decay: float
         ) -> pl.DataFrame:  # fmt: skip
    """Add level, rating and rating_evidence to rows of player, role, date and season."""
    fade = decay ** (pl.col("season") - results["season"].min())
    level = league_level(results).select("role", "date", "level").sort("date")
    return (
        targets.sort("date")
        .join_asof(evidence(results, decay).sort("date"), on="date", by="player",
                   strategy="backward", allow_exact_matches=False, check_sortedness=False)
        .join_asof(level, on="date", by="role", strategy="backward", check_sortedness=False)
        .with_columns(pl.col("gap_total", "n_total").fill_null(0.0) * fade)
        .with_columns(
            (pl.col("level") + pl.col("gap_total") / (pl.col("n_total") + shrinkage))
            .alias("rating"),
            pl.col("n_total").alias("rating_evidence"),
        )
        .drop("gap_total", "n_total")
    )  # fmt: skip


def tune(results: pl.DataFrame, role: bool, shrinkages: Sequence[float], decays: Sequence[float]
         ) -> pl.DataFrame:  # fmt: skip
    """Error in predicting each player's next game in the tuning years, lowest first."""
    target = results.filter(
        pl.col("role") == role, pl.col("n") > 0, pl.col("season").is_between(*TUNING_YEARS)
    )
    miss = pl.col("woba_sum") / pl.col("n") - pl.col("rating")
    error = (pl.col("n") * miss**2).sum() / pl.col("n").sum()
    rows = [
        {"shrinkage": shrinkage, "decay": decay,
         "error": rate(target, results, shrinkage, decay).select(error).item()}
        for decay, shrinkage in product(decays, shrinkages)
    ]  # fmt: skip
    return pl.DataFrame(rows).sort("error")
