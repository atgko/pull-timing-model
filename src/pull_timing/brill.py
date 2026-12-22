"""Reproduce the 2017 times-through-the-order result of Brill, Deshpande and Wyner (2023).

Written from the paper's description, plus details of the data preparation that only their
published scripts show. Their code has no license, so none of it is copied here.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import multinomial
from pull_timing.multinomial import Array

FIRST_SEASON = 2006
PRIOR_SD = 0.05  # spread of a player's quality between seasons
EVENT_SD = 0.5  # spread of single plate appearance outcomes
AVERAGE_WOBA = 0.315
TIMES_THROUGH = 3
BATTERS_PER_ORDER = 9
MIN_BATTERS_FACED = 18
SLOPE = 1  # position of the batter sequence number in the design matrix
FEATURES = (
    "intercept",
    "batter_number",
    "second_time",
    "third_time",
    "batter_quality",
    "pitcher_quality",
    "same_hand",
    "batter_home",
)
# Student-t(7) prior on the slope, by its curvature at zero. Normal(0, 1) on the rest.
PRECISION = tuple(8 / 7 if name == "batter_number" else 1.0 for name in FEATURES)
COLUMNS = (
    "row_idx",
    "YEAR",
    "DATE",
    "GAME_ID",
    "BAT_HOME_IND",
    "BAT_ID",
    "PIT_ID",
    "BATTER_SEQ_NUM",
    "ORDER_CT",
    "HAND_MATCH",
    "EVENT_WOBA_19",
)


@dataclass(frozen=True)
class Estimate:
    mean: float
    low: float
    high: float

    @classmethod
    def from_draws(cls, draws: Array) -> "Estimate":
        low, high = np.quantile(draws, [0.025, 0.975])
        return cls(float(draws.mean()), float(low), float(high))


def convert_csv(source: Path, target: Path) -> None:
    """Store the columns this project uses from the authors' CSV as Parquet."""

    def flag(name: str) -> pl.Expr:
        return pl.col(name).replace_strict({"TRUE": True, "FALSE": False}, default=None)

    partial = target.with_suffix(".partial")
    (
        pl.scan_csv(source, infer_schema=False, null_values=["NA"])
        .select(*COLUMNS, "SP_IND", "WOBA_APP")
        .with_columns(
            pl.col("row_idx", "YEAR", "BAT_HOME_IND", "BATTER_SEQ_NUM", "ORDER_CT").cast(pl.Int32),
            pl.col("EVENT_WOBA_19").cast(pl.Float64),
            flag("HAND_MATCH"),
            flag("SP_IND"),
            flag("WOBA_APP"),
        )
        .sink_parquet(partial)
    )
    partial.replace(target)


def load_starter_appearances(path: Path) -> pl.DataFrame:
    """Plate appearances against starters that count toward wOBA, 2006 to 2019."""
    return (
        pl.scan_parquet(path)
        .filter(pl.col("YEAR").is_between(FIRST_SEASON, 2019), pl.col("SP_IND"), pl.col("WOBA_APP"))
        .select(COLUMNS)
        .collect()
    )


def add_quality(frame: pl.DataFrame, player: str, name: str, *, strict: bool) -> pl.DataFrame:
    """Running quality estimate that starts at last season's wOBA and moves with new results.

    The published scripts average through the current plate appearance, so a small part of the
    outcome leaks into the predictor. strict=True uses only earlier plate appearances.
    """
    seasons = (
        frame.group_by("YEAR", player)
        .agg(pl.col("EVENT_WOBA_19").mean().alias("final"))
        .sort(player, "YEAR")
        .with_columns(pl.col("final").shift(1).over(player).alias("previous"))
    )
    newcomers = seasons.group_by("YEAR").agg(pl.col("previous").median().alias("typical"))
    start = seasons.join(newcomers, on="YEAR").select(
        "YEAR", player, pl.coalesce("previous", "typical").alias("start")
    )

    earlier = pl.col("number") - 1
    total = pl.col("EVENT_WOBA_19").cum_sum().over("YEAR", player)
    evidence = (total - pl.col("EVENT_WOBA_19")) if strict else (total / pl.col("number") * earlier)
    return (
        frame.join(start, on=["YEAR", player])
        .sort("DATE", "row_idx")
        .with_columns(pl.int_range(1, pl.len() + 1).over("YEAR", player).alias("number"))
        .with_columns(
            (
                (evidence / EVENT_SD**2 + pl.col("start") / PRIOR_SD**2)
                / (earlier / EVENT_SD**2 + 1 / PRIOR_SD**2)
            ).alias(name)
        )
        .drop("start", "number")
    )


def eligible_appearances(frame: pl.DataFrame, year: int) -> pl.DataFrame:
    """One season's first three times through the order, leaving out pitchers batting."""
    return (
        frame.filter(pl.col("YEAR") == year)
        .filter(~pl.col("BAT_ID").is_in(pl.col("PIT_ID").unique().implode()).over("GAME_ID"))
        .filter(
            pl.col("ORDER_CT") <= TIMES_THROUGH,
            pl.col("batter_quality").is_between(0, 1, closed="none"),
            pl.col("pitcher_quality").is_between(0, 1, closed="none"),
        )
    )


def long_starts(season: pl.DataFrame) -> pl.DataFrame:
    """Keep starts that reached the end of the second time through the order."""
    last_batter = pl.col("BATTER_SEQ_NUM").max().over("GAME_ID", "PIT_ID")
    return season.filter(last_batter >= MIN_BATTERS_FACED).sort("DATE", "row_idx")


def logit(p: Array) -> Array:
    return np.log(p / (1 - p))


def design_matrix(season: pl.DataFrame) -> Array:
    order = season["ORDER_CT"].to_numpy()
    return np.column_stack(
        [
            np.ones(season.height),
            season["BATTER_SEQ_NUM"].to_numpy(),
            order == 2,
            order == 3,
            logit(season["batter_quality"].to_numpy()),
            logit(season["pitcher_quality"].to_numpy()),
            season["HAND_MATCH"].cast(pl.Float64).fill_null(0.5).to_numpy(),
            season["BAT_HOME_IND"].to_numpy(),
        ]
    ).astype(np.float64)


def reference_design() -> Array:
    """27 batters: average hitter on the road against an average pitcher of the same hand."""
    number = np.arange(1, TIMES_THROUGH * BATTERS_PER_ORDER + 1)
    order = (number - 1) // BATTERS_PER_ORDER + 1
    average = np.full(number.size, logit(np.float64(AVERAGE_WOBA)))
    ones = np.ones(number.size)
    return np.column_stack(
        [ones, number, order == 2, order == 3, average, average, ones, 0 * ones]
    ).astype(np.float64)


def penalties(coefficients: Array, weights: Array) -> Array:
    """Rise in expected wOBA points, first to second and second to third time through."""
    points = 1000 * multinomial.probabilities(reference_design(), coefficients) @ weights
    by_order = points.reshape(*points.shape[:-1], TIMES_THROUGH, BATTERS_PER_ORDER).mean(axis=-1)
    return np.diff(by_order, axis=-1)


def reproduce(
    season: pl.DataFrame, draws: int = 4000, resamples: int = 200, seed: int = 2017
) -> dict[str, tuple[Estimate, Estimate]]:
    """Penalty estimates with the paper's constraint, and from a bootstrap without it."""
    rng = np.random.default_rng(seed)
    design = design_matrix(season)
    weights, outcome = np.unique(season["EVENT_WOBA_19"].to_numpy(), return_inverse=True)
    precision = np.repeat(np.array(PRECISION)[:, None], len(weights) - 1, axis=1)
    fitted = multinomial.fit(design, outcome, precision)
    posterior = penalties(multinomial.sample(fitted, draws, rng, positive_feature=SLOPE), weights)

    starts = season.select(pl.struct("GAME_ID", "PIT_ID").rank("dense")).to_series().to_numpy() - 1
    count = int(starts.max()) + 1
    resampled = []
    for _ in range(resamples):
        copies = np.bincount(rng.integers(count, size=count), minlength=count)
        refit = multinomial.fit(
            design, outcome, precision, copies[starts].astype(np.float64), start=fitted.coefficients
        )
        resampled.append(penalties(refit.coefficients, weights))
    bootstrap = np.array(resampled)

    def pair(values: Array) -> tuple[Estimate, Estimate]:
        return Estimate.from_draws(values[:, 0]), Estimate.from_draws(values[:, 1])

    return {"constrained": pair(posterior), "bootstrap": pair(bootstrap)}
