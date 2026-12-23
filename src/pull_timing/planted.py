"""Planted-effect test: can the pipeline find pull-timing habits we put there ourselves?

Takes real starts from 2015 to 2022 up to the second time through the order, for realistic
pitchers, lineups and bullpens. Results after that are simulated from a known model, and
simulated managers pull a set number of batters before or after the point where that model
favours the bullpen. The whole pipeline is then refitted on the simulated results alone.

Prints only planted and recovered differences. It never shows where the pull points fall,
because that would hint at real results before the bullpen cost has been chosen.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import baselines, features, outcome, relief, value
from pull_timing.baselines import Array
from pull_timing.config import data_dir
from pull_timing.plays import KINDS, SIDE
from pull_timing.results import load_results

BLOCKS = outcome.VERSIONS[outcome.CHOSEN]
LONGEST = 20  # batters simulated past the start of the second time through
MANAGER_NOISE = 3.0  # how much simulated managers vary around their habit, in batters
KEYS = [*SIDE, "starter"]


@dataclass(frozen=True)
class World:
    """The known truth, and the real material the simulation is built on."""

    path: pl.DataFrame  # every start carried on to LONGEST batters
    relief_rows: pl.DataFrame
    pen: value.Relief
    starter: outcome.Model
    reach: Array


def load_world(root: Path, starts: int, rng: np.random.Generator) -> World:
    """Fit the known truth on 2015 to 2022 and pick real starts to build on."""
    years = range(baselines.TRAIN_YEARS[0], baselines.TRAIN_YEARS[1] + 1)
    results = load_results(root, range(baselines.HISTORY_YEAR, years[-1] + 1))
    folder = root / "processed"
    columns = [*baselines.DECISION_COLUMNS, "known_lineup", "outs_pre", "out_window_batters"]
    decisions = pl.concat(
        pl.read_parquet(folder / "decisions" / f"{year}.parquet", columns=columns) for year in years
    ).filter(pl.col("gametype") == "regular", ~pl.any_horizontal(baselines.EXCLUDE))
    first = decisions.filter(pl.col("pa_number") == pl.col("pa_number").min().over(SIDE))
    first = first.filter(~pl.col("pulled")).sort(SIDE)
    chosen = first[np.sort(rng.choice(first.height, min(starts, first.height), replace=False))]
    path = value.project(chosen, LONGEST).with_columns(pl.col("outs_pre").cast(pl.Int64))
    games = pl.read_parquet(folder / "bullpen" / "games.parquet")
    pool = pl.read_parquet(folder / "bullpen" / "pool.parquet").join(
        chosen.select(SIDE), on=SIDE, how="semi"
    )
    path = baselines.add_park(features.add_features(path, results, games), results)
    # look_ahead also carries the baselines' ratings, which this model does not use.
    unused = {f"next_{n}_{name}": pl.lit(0.0) for n in (1, 2, 3) for name in ("gap", "pitcher")}
    path = path.with_columns(**unused).with_columns(
        *[pl.col(f"next_{n}_batter_is_pitcher").cast(pl.Float64).alias(f"next_{n}_pitcher")
          for n in (1, 2, 3)]
    ).drop(
        "known_lineup", "site", "gametype", *baselines.EXCLUDE, *features.NAMES,
        *[f"{name}_batter_is_pitcher" for name in features.NAMES],
    )  # fmt: skip
    relief_rows = relief.relief_rows(results, years[0])
    pen = value.Relief(
        outcome.fit(relief_rows, BLOCKS), relief.pen_profile(pool, results),
        features.kind_levels(results, relief=True),
    )  # fmt: skip
    starter = outcome.fit(outcome.load_rows(root).filter(pl.col("season") <= years[-1]), BLOCKS)
    return World(path, relief_rows, pen, starter, value.reach_chances(decisions))


def draw_kinds(chances: Array, rng: np.random.Generator) -> pl.Series:
    picks = (chances.cumsum(axis=1) > rng.random((len(chances), 1))).argmax(axis=1)
    return pl.Series("kind", np.array(KINDS)[picks])


def tilt(chances: Array, form: Array) -> Array:
    """Make results better for hitters when form is positive, by raising every non-out."""
    odds = chances.copy()
    odds[:, 2:] *= np.exp(form)[:, None]
    return odds / odds.sum(axis=1, keepdims=True)


def simulate(world: World, choices: value.Choices, shift: float, form_spread: float,
             sees_form: float, rng: np.random.Generator
             ) -> tuple[pl.DataFrame, tuple[pl.DataFrame, pl.DataFrame], float]:  # fmt: skip
    """One simulated league: decision points, simulated results and the planted answer.

    form is how hittable a starter is that day, unknown to the model. With sees_form above zero
    the manager notices, and pulls hittable starters sooner.
    """
    truth = value.decision_values(world.path, world.starter, world.pen, world.reach)
    index = pl.int_range(pl.len()).over(KEYS)
    truth = truth.sort(*SIDE, "pa_number").with_columns(index.alias("at"))
    points = truth.group_by(KEYS).agg(
        pl.col("at").filter(pl.col("value") > choices.cost_runs).min().fill_null(LONGEST)
        .alias("model")
    ).sort(KEYS)  # fmt: skip
    form = rng.normal(0, 1, points.height)
    habit = points["model"].to_numpy() + shift - sees_form * form
    exits = np.rint(habit + rng.normal(0, MANAGER_NOISE, points.height))
    last = LONGEST - choices.cap - 1
    points = points.with_columns(
        pl.Series("exit", np.clip(exits, 1, last).astype(int)), pl.Series("form", form)
    )
    frame = (
        world.path.sort(*SIDE, "pa_number")
        .with_columns(index.alias("at"))
        .join(points, on=KEYS)
        .filter(pl.col("at") <= pl.col("exit") + choices.cap)
        .with_columns(
            (pl.col("at") == pl.col("exit")).alias("pulled"),
            pl.max_horizontal(0, pl.col("at") - pl.col("exit")).alias("projected"),
        )
    )
    rows = baselines.look_ahead(frame, value.NO_MANAGER, outcome.HITTER_COLUMNS)
    now = rows.filter(pl.col("step") == 0)
    chances = tilt(outcome.predict(now, world.starter), form_spread * now["form"].to_numpy())
    seen = now.with_columns(draw_kinds(chances, rng)).filter(pl.col("at") < pl.col("exit"))
    rested = world.relief_rows
    rested = rested.with_columns(draw_kinds(outcome.predict(rested, world.pen.model), rng))
    planted = value.pull_timing(
        value.decision_values(frame, world.starter, world.pen, world.reach), choices
    )["batters_late"].mean()
    return frame, (seen, rested), planted


def recover(world: World, choices: value.Choices, frame: pl.DataFrame,
            seen: tuple[pl.DataFrame, pl.DataFrame], draws: int, rng: np.random.Generator
            ) -> tuple[float, float, float]:  # fmt: skip
    """Average batters late from the simulated results alone, with a bootstrap interval."""
    rows, rested = seen
    starter, reliever = outcome.fit(rows, BLOCKS), outcome.fit(rested, BLOCKS)

    def average(one: outcome.Model, other: outcome.Model) -> float:
        pen = value.Relief(other, world.pen.profile, world.pen.levels)
        found = value.decision_values(frame, one, pen, world.reach)
        return value.pull_timing(found, choices)["batters_late"].mean()

    best = average(starter, reliever)
    pairs = zip(
        value.resampled(rows, starter, draws, rng),
        value.resampled(rested, reliever, draws, rng, cluster="pitcher"),
        strict=True,
    )
    low, high = value.interval(np.array([average(*pair) for pair in pairs]))
    return best, float(low), float(high)


SCENARIOS = {  # habit in batters, spread of form, how much the manager acts on form
    "no habit": (0.0, 0.0, 0.0),
    "small, late": (1.0, 0.0, 0.0),
    "large, late": (4.0, 0.0, 0.0),
    "large, early": (-4.0, 0.0, 0.0),
    "no habit, manager sees form": (0.0, 0.15, 3.0),
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that planted pull-timing habits are found.")
    parser.add_argument("--cost", type=float, required=True, help="bullpen cost in runs")
    parser.add_argument("--cap", type=int, required=True, help="batters projected past the exit")
    parser.add_argument("--starts", type=int, default=30_000)
    parser.add_argument("--draws", type=int, default=20)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args(argv)
    rng = np.random.default_rng(args.seed)
    choices = value.Choices(args.cost, args.cap)
    world = load_world(data_dir(), args.starts, rng)
    none = None
    for name, scenario in SCENARIOS.items():
        frame, seen, planted = simulate(world, choices, *scenario, rng)
        found, low, high = recover(world, choices, frame, seen, args.draws, rng)
        none = planted if none is None else none
        verdict = "found" if low <= planted <= high else "MISSED"
        print(f"{name:<30} planted {planted - none:+.2f}  recovered {found - none:+.2f} "
              f"({low - none:+.2f} to {high - none:+.2f})  {verdict}", flush=True)  # fmt: skip
    return 0
