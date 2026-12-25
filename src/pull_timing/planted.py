"""Planted-effect test: can the pipeline find pull-timing habits we put there ourselves?

Takes real starts from 2015 to 2022 up to the second time through the order, for realistic
pitchers, lineups and bullpens. Results after that are simulated from a known model. Each
starter also has good and bad days, which the pipeline is never told about. Ten teams pull
early, ten late and ten on time, and some teams can see how sharp their starter is that day.
The whole pipeline is then refitted on the simulated results alone.

Three measures are judged, each as a team against the league average:
- batters longer than the average manager (hooks.py), against the habit that was planted
- runs lost to timing, against what a perfect model would say
- batters late against the model, against the habit. It is no longer reported, but kept to compare.

Prints only planted and recovered differences. It never shows where the pull points fall,
because that would hint at real results before the bullpen cost has been chosen.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import baselines, features, form, hooks, outcome, relief, value
from pull_timing.baselines import Array
from pull_timing.config import data_dir
from pull_timing.plays import KINDS, SIDE
from pull_timing.results import load_results

LONGEST = 20  # batters simulated past the start of the second time through
MANAGER_NOISE = 3.0  # how much simulated managers vary around their habit, in batters
HABITS = (-1.5, 0.0, 1.5)  # batters late, one habit per third of the teams
FORM_SPREAD = 0.15  # log-odds, about 33 wOBA points, as measured by form.py
RATING_ERROR = 0.05  # how far a starter's true level sits from his rating all season
REACTION = 2.0  # batters sooner per standard deviation of bad results the first time through
KEYS = [*SIDE, "starter"]
TRUTH = {"batters_longer": "habit", "runs_lost": "runs_lost", "batters_late": "habit"}


@dataclass(frozen=True)
class World:
    """The known truth, and the real material the simulation is built on."""

    path: pl.DataFrame  # every start carried on to LONGEST batters
    relief_rows: pl.DataFrame
    pen: value.Relief
    starter: outcome.Model  # makes the results
    judge: outcome.Model  # also knows the day so far, and decides the right pull point
    reach: Array


def load_world(root: Path, starts: int, rng: np.random.Generator) -> World:
    """Fit the known truth on 2015 to 2022 and pick real starts to build on."""
    years = range(baselines.TRAIN_YEARS[0], baselines.TRAIN_YEARS[1] + 1)
    results = load_results(root, range(baselines.HISTORY_YEAR, years[-1] + 1))
    folder = root / "processed"
    columns = [*dict.fromkeys([*baselines.DECISION_COLUMNS, *hooks.STATE, "known_lineup",
                               "out_window_batters"])]  # fmt: skip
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
        outcome.fit(relief_rows, outcome.WITHOUT_DAY), relief.pen_profile(pool, results),
        features.kind_levels(results, relief=True),
    )  # fmt: skip
    path = relief.add_pen(path, pen.profile)
    rows = outcome.load_rows(root).filter(pl.col("season") <= years[-1])
    return World(path, relief_rows, pen, outcome.fit(rows, outcome.WITHOUT_DAY),
                 outcome.fit(rows, outcome.WITH_DAY), value.reach_chances(decisions))  # fmt: skip


def by_season(frame: pl.DataFrame, work: Callable[[pl.DataFrame], pl.DataFrame]) -> pl.DataFrame:
    """Do the wide, memory-hungry steps one season at a time. Starts never span seasons."""
    years = frame["season"].unique().sort()
    parts = [work(frame.filter(pl.col("season") == year)) for year in years]
    return pl.concat(parts).sort(*SIDE, "pa_number")


def draw_kinds(chances: Array, rng: np.random.Generator) -> pl.Series:
    picks = (chances.cumsum(axis=1) > rng.random((len(chances), 1))).argmax(axis=1)
    return pl.Series("kind", np.array(KINDS)[picks])


def tilt(chances: Array, form: Array) -> Array:
    """Make results better for hitters when form is positive, by raising every non-out."""
    odds = chances.copy()
    odds[:, 2:] *= np.exp(form)[:, None]
    return odds / odds.sum(axis=1, keepdims=True)


@dataclass(frozen=True)
class League:
    """One simulated league and the planted answer for every start."""

    frame: pl.DataFrame
    seen: pl.DataFrame  # results the pipeline may learn from
    rested: pl.DataFrame
    planted: pl.DataFrame  # what each habit did to the exit, and what a perfect model would say


def simulate(world: World, choices: value.Choices, sees_form: dict[str, float],
             rng: np.random.Generator) -> League:  # fmt: skip
    """Play out every start. sees_form says how many batters each team acts on form."""
    path = world.path.sort(*SIDE, "pa_number").with_columns(
        pl.int_range(pl.len()).over(KEYS).alias("at"), pl.lit(0.0).alias("day")
    )
    first = path.filter(pl.col("at") == 0)
    shape = (first.height, LONGEST)
    teams = sorted(sees_form)
    habit = first["pitteam"].replace_strict(
        {team: HABITS[i % len(HABITS)] for i, team in enumerate(teams)}
    ).to_numpy()  # fmt: skip
    sees = first["pitteam"].replace_strict(sees_form, return_dtype=pl.Float64).to_numpy()
    sharp = rng.normal(0, 1, shape[0])  # positive means hittable today
    seasons = baselines.codes(first.select(pl.struct("starter", "season")).to_series())
    level = FORM_SPREAD * sharp + rng.normal(0, RATING_ERROR, seasons.max() + 1)[seasons]

    now = by_season(path, lambda part: baselines.look_ahead(
        part, value.NO_MANAGER, outcome.HITTER_COLUMNS).filter(pl.col("step") == 0))  # fmt: skip
    usual = outcome.predict(now, world.starter)
    chances = tilt(usual, np.repeat(level, LONGEST))
    kinds = draw_kinds(chances, rng)
    points = np.array(outcome.WEIGHTS)[(kinds.to_numpy()[:, None] == np.array(KINDS)).argmax(1)]
    expected = usual @ outcome.WEIGHTS
    noise = np.sqrt((usual @ outcome.WEIGHTS**2 - expected**2).mean())
    opening = 9 * (chances @ outcome.WEIGHTS - expected).reshape(shape).mean(axis=1)
    opening += rng.normal(0, 3 * noise, shape[0])  # the first time through
    surprise = (points - expected).reshape(shape)
    before = opening[:, None] + np.cumsum(surprise, axis=1) - surprise
    day = before / (9 + np.arange(LONGEST) + form.DAY_SHRINKAGE)

    truth = by_season(
        path.with_columns(pl.Series("day", day.ravel())),
        lambda part: value.decision_values(part, world.judge, world.pen, world.reach),
    )
    favours = truth["value"].to_numpy().reshape(shape) > choices.cost_runs
    right = np.where(favours.any(axis=1), favours.argmax(axis=1), LONGEST)
    usual_exit = right - sees * sharp - REACTION * opening / (3 * noise)
    usual_exit += rng.normal(0, MANAGER_NOISE, shape[0])

    def leave(wanted: Array) -> Array:
        return np.clip(np.rint(wanted), 1, LONGEST - choices.cap - 1).astype(int)

    exits = leave(usual_exit + habit)
    moved = first.select(KEYS).with_columns(pl.Series("habit", exits - leave(usual_exit)))

    at, leaves = np.tile(np.arange(LONGEST), shape[0]), np.repeat(exits, LONGEST)
    known = day[np.repeat(np.arange(shape[0]), LONGEST), np.minimum(at, leaves)]
    added = [pl.Series("day", known), pl.Series("pulled", at == leaves),
             pl.Series("projected", np.maximum(0, at - leaves))]  # fmt: skip
    frame = path.with_columns(added).filter(pl.Series(at <= leaves + choices.cap))
    seen = now.with_columns(*added, kinds).filter(pl.Series(at < leaves))
    rested = world.relief_rows.with_columns(
        draw_kinds(outcome.predict(world.relief_rows, world.pen.model), rng)
    )
    planted = timing(world, choices, frame, world.judge, world.pen.model).join(moved, on=KEYS)
    return League(frame, seen, rested, planted)


def timing(world: World, choices: value.Choices, frame: pl.DataFrame, starter: outcome.Model,
           reliever: outcome.Model) -> pl.DataFrame:  # fmt: skip
    """Runs lost and batters late for every start, as judged by one pair of models."""
    pen = value.Relief(reliever, world.pen.profile, world.pen.levels)
    values = by_season(frame, lambda part: value.decision_values(part, starter, pen, world.reach))
    late = value.pull_timing(values, choices).select(*KEYS, "batters_late")
    return (
        frame.select(*KEYS, "season").unique()
        .join(late, on=KEYS).join(value.runs_lost(values, choices), on=KEYS).sort(KEYS)
    )  # fmt: skip


def recover(world: World, choices: value.Choices, league: League, draws: int,
            rng: np.random.Generator) -> tuple[pl.DataFrame, list[pl.DataFrame]]:  # fmt: skip
    """Every measure from the simulated results alone, then again from resampled pitchers."""
    starter = outcome.fit(league.seen, outcome.WITH_DAY)
    reliever = outcome.fit(league.rested, outcome.WITHOUT_DAY)
    pairs = zip(
        value.resampled(league.seen, starter, draws, rng),
        value.resampled(league.rested, reliever, draws, rng, cluster="pitcher"),
        strict=True,
    )
    longer = hooks.batters_longer(league.frame.filter(pl.col("projected") == 0))
    best = timing(world, choices, league.frame, starter, reliever).join(
        longer.drop("season"), on=KEYS
    )
    return best, [timing(world, choices, league.frame, *pair) for pair in pairs]


def score(planted: pl.DataFrame, found: pl.DataFrame, draws: Sequence[pl.DataFrame],
          sees_form: dict[str, float], measure: str) -> dict[str, float]:  # fmt: skip
    """How close one measure's team figures are to the truth, by team-season and over all seasons."""
    target = TRUTH[measure]
    refits = [] if measure == "batters_longer" else draws  # it does not use the refitted models
    truth = planted.rename({target: "true"}).select(*KEYS, "season", "true")

    def teams(group: Sequence[str]) -> pl.DataFrame:
        right = value.against_league(truth, [], "true", group).select(*group, "true")
        return value.against_league(found, refits, measure, group).join(right, on=group)

    def match(table: pl.DataFrame) -> float:
        return float(np.corrcoef(table["true"].to_numpy(), table[measure].to_numpy())[0, 1])

    each, combined = teams(value.TEAM_SEASON), teams(("pitteam",))
    miss = pl.col(measure) - pl.col("true")
    readers = pl.col("pitteam").is_in([team for team, size in sees_form.items() if size > 0])
    summary = each.select(
        miss.pow(2).mean().sqrt().alias("typical_miss"),
        (miss.abs() <= pl.col("margin")).mean().alias("covered"),
        (miss.filter(readers).mean() - miss.filter(~readers).mean()).alias("reader_bias"),
    ).row(0, named=True)
    return {
        "match": match(each), "match_all_seasons": match(combined),
        "slope": float(np.polyfit(each["true"].to_numpy(), each[measure].to_numpy(), 1)[0]),
        "interval": each["margin"].mean(),
        "interval_all_seasons": combined["margin"].mean(),
        "covered_all_seasons": combined.select(
            (miss.abs() <= pl.col("margin")).mean()).item(),
        "true_mean": truth["true"].mean(), "found_mean": found[measure].mean(),
        **{name: float("nan") if v is None else v for name, v in summary.items()},
    }  # fmt: skip


# How many batters sooner a team pulls per standard deviation of bad form that only it can see.
LEAGUES = {"nobody sees form": (0.0, 0.0), "half the teams see form": (0.0, 3.0),
           "every team sees some form": (1.5, 1.5), "every team sees form": (3.0, 3.0)}  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that planted pull-timing habits are found.")
    parser.add_argument("--cost", type=float, required=True, help="bullpen cost in runs")
    parser.add_argument("--cap", type=int, required=True, help="batters projected past the exit")
    parser.add_argument("--starts", type=int, default=30_000)
    parser.add_argument("--draws", type=int, default=8)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args(argv)
    rng = np.random.default_rng(args.seed)
    choices = value.Choices(args.cost, args.cap)
    world = load_world(data_dir(), args.starts, rng)
    teams = world.path["pitteam"].unique().sort().to_list()
    for name, sizes in LEAGUES.items():
        sees_form = {team: sizes[i % 2] for i, team in enumerate(teams)}
        league = simulate(world, choices, sees_form, rng)
        found, draws = recover(world, choices, league, args.draws, rng)
        for measure in TRUTH:
            result = score(league.planted, found, draws, sees_form, measure)
            print(f"{name}, {measure}: " + ", ".join(f"{k} {v:+.3f}" for k, v in result.items()),
                  flush=True)  # fmt: skip
    return 0
