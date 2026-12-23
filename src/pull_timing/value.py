"""Decision value and pull point: when did the numbers favour the bullpen, and by how much?

The value of pulling is what the starter would be expected to allow over the next three batters,
minus what the average rested reliever would, minus the cost of using a reliever today. The
model's pull point is the first decision point where that is above zero.

The bullpen cost and how far to project past the exit are choices, not estimates. They have no
defaults here, because they must be fixed before any team results are seen.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np
import polars as pl

from pull_timing import outcome, relief
from pull_timing.baselines import Array, look_ahead
from pull_timing.decisions import ORDER_SIZE, WINDOW
from pull_timing.plays import SIDE

WOBA_SCALE = 1.157  # turns wOBA into runs, for the 2019 weights used throughout
NO_MANAGER = np.zeros(3)
START = [*SIDE, "starter"]


@dataclass(frozen=True)
class Choices:
    """Settings that must be written down before any team results are seen."""

    cost_runs: float  # what using a reliever today costs, in runs
    cap: int  # how many batters past the exit to project


@dataclass(frozen=True)
class Relief:
    """Everything needed to say what the average rested reliever would do."""

    model: outcome.Model
    profile: pl.DataFrame  # from relief.pen_profile
    levels: pl.DataFrame  # from features.kind_levels(results, relief=True)


def reach_chances(decisions: pl.DataFrame) -> Array:
    """Chance that each of the next three hitters bats this inning, by outs (0, 1, 2).

    A last row holds the average, for projected decisions where the outs are not known.
    """
    seen = [(pl.col("out_window_batters") > step).mean().alias(str(step)) for step in range(WINDOW)]
    by_outs = decisions.group_by("outs_pre").agg(seen).sort("outs_pre").drop("outs_pre")
    return np.vstack([by_outs.to_numpy(), decisions.select(seen).to_numpy()])


def project(exits: pl.DataFrame, cap: int) -> pl.DataFrame:
    """Carry each starter on past his exit, as if left in against the next hitters.

    exits holds the first batter after each pull. The pitch count grows at his own rate so far
    and the lineup is the one known at the exit. The outs are unknown, so they are left empty.
    """
    pace = pl.col("pitches") / pl.col("batters_faced")
    ahead = []
    for extra in range(1, cap + 1):
        slots = [(pl.col("lp") - 1 + extra + step) % ORDER_SIZE for step in range(WINDOW)]
        ahead.append(
            exits.with_columns(
                (pl.col("pa_number") + extra).alias("pa_number"),
                (pl.col("pitches") + extra * pace).alias("pitches"),
                (pl.col("batters_faced") + extra).alias("batters_faced"),
                (slots[0] + 1).alias("lp"),
                *[pl.col("known_lineup").list.get(slot).alias(f"next_{step + 1}")
                  for step, slot in enumerate(slots)],
                pl.lit(None, pl.Int64).alias("outs_pre"),
                pl.lit(extra).alias("projected"),
            )
        )  # fmt: skip
    return pl.concat(ahead)


def decision_values(frame: pl.DataFrame, starter: outcome.Model, pen: Relief, reach: Array
                    ) -> pl.DataFrame:  # fmt: skip
    """Runs saved by pulling at each decision point, before the bullpen cost.

    frame has the columns made by features.add_features and baselines.add_park.
    """
    rows = look_ahead(frame, NO_MANAGER, outcome.HITTER_COLUMNS)
    gap = outcome.predict(rows, starter) @ outcome.WEIGHTS - relief.expected_relief(
        rows, pen.profile, pen.levels, pen.model
    )
    outs = rows["outs_pre"].fill_null(len(reach) - 1).to_numpy()
    runs = reach[outs, rows["step"].to_numpy()] * gap / WOBA_SCALE
    return (
        rows.select(*START, "pa_number", "pulled", "projected", pl.Series("value", runs))
        .group_by(*START, "pa_number", "pulled", "projected")
        .agg(pl.col("value").sum())
        .sort(*SIDE, "pa_number")
    )


def pull_timing(values: pl.DataFrame, choices: Choices) -> pl.DataFrame:
    """Batters late (positive) or early (negative) for each start.

    A start with no pull is measured from the batter after the last one faced. If the model
    would still not have pulled by the cap, the start counts as early by the cap and is marked.
    """
    favours_pull = pl.col("value") > choices.cost_runs
    real = pl.col("projected") == 0
    starts = values.group_by(START).agg(
        pl.col("pa_number").filter(pl.col("pulled") & real).min().alias("pulled_at"),
        (pl.col("pa_number").filter(real).max() + 1).alias("ended_at"),
        pl.col("pa_number").filter(real).min().alias("first"),
        pl.col("pa_number").filter(favours_pull).min().alias("model_at"),
    )
    actual = pl.coalesce("pulled_at", "ended_at")
    never = pl.col("model_at").is_null()
    return (
        starts.with_columns(
            pl.when(never & pl.col("pulled_at").is_null()).then(0)
            .when(never).then(-choices.cap)
            .otherwise(actual - pl.col("model_at")).alias("batters_late"),
            (never & pl.col("pulled_at").is_not_null()).alias("hit_cap"),
            (pl.col("model_at") > actual).fill_null(never).alias("projected"),
            # The model wanted him out at the first moment scored, so "late" is a minimum.
            (pl.col("model_at") == pl.col("first")).fill_null(False).alias("from_the_start"),
        )
        .drop("first", "ended_at")
        .sort(SIDE)
    )  # fmt: skip


def resampled(rows: pl.DataFrame, fitted: outcome.Model, draws: int, rng: np.random.Generator,
              cluster: str = "starter") -> Iterator[outcome.Model]:  # fmt: skip
    """Refit the model with pitchers drawn at random with replacement, for intervals."""
    now = rows.filter(pl.col("step") == 0)
    groups = now[cluster].rank("dense").to_numpy().astype(int) - 1
    count = groups.max() + 1
    for _ in range(draws):
        copies = np.bincount(rng.integers(count, size=count), minlength=count)
        yield outcome.fit(
            now, fitted.blocks, copies[groups].astype(float), fitted.fitted.coefficients
        )


def against_league(starts: pl.DataFrame, draws: Sequence[pl.DataFrame]) -> pl.DataFrame:
    """Each team-season's average batters late, minus the league's, with a standard error.

    The error has two parts. One is how much the figure differs between refitted models (draws).
    The other is how much it varies between the team's own starters. Starts are grouped by
    starter, so a rating that is wrong all season counts once rather than thirty times.

    Refits are used only for their spread. Extra noise makes a first crossing come sooner, so
    their average sits away from the estimate and percentiles would be off centre.
    """
    group = ["pitteam", "season"]

    def relative(frame: pl.DataFrame) -> pl.DataFrame:
        league = pl.col("batters_late").mean().over("season")
        return frame.with_columns((pl.col("batters_late") - league).alias("gap"))

    each = relative(starts)
    teams = each.group_by(group).agg(pl.col("gap").mean().alias("batters_late"),
                                     pl.len().alias("starts"))  # fmt: skip
    between = (
        each.join(teams.select(*group, pl.col("batters_late").alias("team")), on=group)
        .group_by(*group, "starter")
        .agg((pl.col("gap") - pl.col("team")).sum().alias("total"))
        .group_by(group)
        .agg(pl.col("total").pow(2).sum().alias("squares"), pl.len().alias("arms"))
    )
    correction = pl.col("arms") / (pl.col("arms") - 1).clip(1)
    teams = teams.join(between, on=group).with_columns(
        (pl.col("squares") * correction / pl.col("starts") ** 2).alias("variance")
    )
    if draws:
        spread = (
            pl.concat(relative(d).group_by(group).agg(pl.col("gap").mean()) for d in draws)
            .group_by(group)
            .agg(pl.col("gap").var().fill_null(0.0).alias("model_variance"))
        )
        teams = teams.join(spread, on=group).with_columns(
            (pl.col("variance") + pl.col("model_variance")).alias("variance")
        )
    return teams.select(
        *group, "starts", "batters_late", pl.col("variance").sqrt().alias("error")
    ).sort(group)
