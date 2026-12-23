"""The league report: every team against the average manager, and what its timing cost.

Refuses to run until Gate 1 has been run. Writes one JSON file for the website.

--rehearse checks the whole pipeline on real 2022 starts with made-up exits, chosen at random. They
always come before the real exit, so they still hint at it. No team figure is printed.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import baselines, features, form, gate, hooks, outcome, relief, value
from pull_timing.config import data_dir
from pull_timing.plays import SIDE
from pull_timing.results import load_results

CHOICES = value.Choices(cost_runs=0.02, cap=6)
FIRST, LAST = 2015, 2026
HISTORY = (2015, 2025)
REHEARSAL = 2022
MOVED = {"ATH": "OAK"}  # one franchise, renamed when it left Oakland
NO_HIT_INNING = 7
MEASURES = ("batters_longer", "runs_lost")
NOTICE = ("The information used here was obtained free of charge from and is copyrighted by "
          "Retrosheet. Interested parties may contact Retrosheet at \"www.retrosheet.org\".")  # fmt: skip


@dataclass(frozen=True)
class Fitted:
    """The frozen models, each with refits for the ranges."""

    starter: list[outcome.Model]  # the first is the estimate, the rest are refits
    reliever: list[outcome.Model]
    expected: outcome.Model  # what a starter's day is judged against
    levels: pl.DataFrame
    reach: baselines.Array


def load_decisions(root: Path, year: int) -> pl.DataFrame:
    columns = [*dict.fromkeys([*baselines.DECISION_COLUMNS, *hooks.STATE, "known_lineup",
                               "out_window_batters"])]  # fmt: skip
    frame = pl.read_parquet(root / "processed" / "decisions" / f"{year}.parquet", columns=columns)
    return frame.filter(pl.col("gametype") == "regular", ~pl.any_horizontal(baselines.EXCLUDE))


def fit_models(root: Path, results: pl.DataFrame, draws: int, rng: np.random.Generator) -> Fitted:
    """Fit on 2015 to 2022 only, whatever seasons are reported."""
    first, last = baselines.TRAIN_YEARS
    rows = outcome.load_rows(root).filter(pl.col("season") <= last)
    relievers = relief.relief_rows(results.filter(pl.col("season") <= last), first)
    faced = form.starter_rows(results.filter(pl.col("season") <= last), first)
    starter = outcome.fit(rows, outcome.WITH_DAY)
    reliever = outcome.fit(relievers, outcome.WITHOUT_DAY)
    decisions = pl.concat(load_decisions(root, year) for year in range(first, last + 1))
    return Fitted(
        [starter, *value.resampled(rows, starter, draws, rng)],
        [reliever, *value.resampled(relievers, reliever, draws, rng, cluster="pitcher")],
        outcome.fit(faced, outcome.WITHOUT_DAY),
        features.kind_levels(results, relief=True),
        value.reach_chances(decisions),
    )


def random_exits(decisions: pl.DataFrame, rng: np.random.Generator) -> pl.DataFrame:
    """Forget every real exit and end each start at a random moment before it."""
    at = pl.int_range(pl.len()).over(SIDE)
    starts = decisions.group_by(SIDE).agg((pl.len() - 1).alias("last")).sort(SIDE)
    ends = 1 + np.floor(rng.random(starts.height) * starts["last"].to_numpy()).astype(int)
    return (
        decisions.sort(*SIDE, "pa_number")
        .join(starts.select(*SIDE, end=pl.Series(ends)), on=SIDE, maintain_order="left")
        .filter(at <= pl.col("end"))
        .with_columns((at == pl.col("end")).alias("pulled"))
        .drop("end")
    )


def season_frame(root: Path, decisions: pl.DataFrame, results: pl.DataFrame,
                 expected: outcome.Model) -> tuple[pl.DataFrame, pl.DataFrame]:  # fmt: skip
    """One season's decision points carried past each exit, and that season's bullpens."""
    year = decisions["season"][0]
    folder = root / "processed" / "bullpen"
    real = decisions.with_columns(pl.lit(0).alias("projected"))
    frame = pl.concat(
        [real, value.project(real.filter("pulled"), CHOICES.cap).select(real.columns)],
        how="vertical_relaxed",
    ).drop("known_lineup")
    frame = features.add_features(frame, results, pl.read_parquet(folder / "games.parquet"))
    # look_ahead also carries the baselines' ratings, which this model does not use.
    frame = baselines.add_park(frame, results).with_columns(
        **{f"next_{n}_gap": pl.lit(0.0) for n in (1, 2, 3)},
        **{f"next_{n}_pitcher": pl.col(f"next_{n}_batter_is_pitcher").cast(pl.Float64)
           for n in (1, 2, 3)},
    )  # fmt: skip
    pool = pl.read_parquet(folder / "pool.parquet").filter(pl.col("season") == year)
    profile = relief.pen_profile(pool, results)
    frame = relief.add_pen(frame, profile)
    faced = form.starter_rows(results, year).filter(pl.col("season") == year)
    frame = form.add_day(frame, faced, expected).with_columns(
        # Nothing more is learned about his day once he is out.
        pl.when(pl.col("projected") == 0).then("day")
        .forward_fill().over(SIDE, order_by="pa_number").alias("day")
    )  # fmt: skip
    return frame.sort(*SIDE, "pa_number"), profile


def measure(frame: pl.DataFrame, profile: pl.DataFrame, fitted: Fitted) -> list[pl.DataFrame]:
    """Both measures for every start in a season, then the runs again from each pair of refits."""
    late = (pl.col("no_hitter") & (pl.col("inning") >= NO_HIT_INNING)
            & (pl.col("projected") == 0))  # fmt: skip
    starts = frame.group_by(hooks.KEYS).agg(
        pl.col("date").first(), late.any().alias("no_hit_bid"),
        pl.col("pitches").filter(pl.col("projected") == 0).last().alias("pitches"),
    )  # fmt: skip
    tables = []
    for pair in zip(fitted.starter, fitted.reliever, strict=True):
        pen = value.Relief(pair[1], profile, fitted.levels)
        values = value.decision_values(frame, pair[0], pen, fitted.reach)
        tables.append(starts.join(value.runs_lost(values, CHOICES), on=value.START))
    longer = hooks.batters_longer(frame.filter(pl.col("projected") == 0))
    return [tables[0].join(longer, on=hooks.KEYS), *tables[1:]]


def league(tables: Sequence[pl.DataFrame], group: Sequence[str]) -> list[dict]:
    """Every team against the league for both measures. Late no-hit bids are left out."""
    best, *draws = [
        table.filter(~pl.col("no_hit_bid")).with_columns(pl.col("pitteam").replace(MOVED))
        for table in tables
    ]
    found = None
    for name in MEASURES:
        refits = draws if name == "runs_lost" else []
        table = value.against_league(best, refits, name, group).select(
            *group, "starts", name, pl.col("margin").alias(f"{name}_margin")
        )
        found = table if found is None else found.join(table.drop("starts"), on=group)
    return found.sort(group).to_dicts()


def build(root: Path, years: Sequence[int], draws: int, rng: np.random.Generator,
          made_up: bool = False) -> list[pl.DataFrame]:  # fmt: skip
    """Per-start tables for the seasons asked for: the estimate first, then one per refit."""
    results = load_results(root, range(baselines.HISTORY_YEAR, max(years) + 1))
    fitted = fit_models(root, results, draws, rng)
    seasons = []
    for year in years:
        decisions = load_decisions(root, year)
        if made_up:
            decisions = random_exits(decisions, rng)
        frame, profile = season_frame(root, decisions, results, fitted.expected)
        seasons.append(measure(frame, profile, fitted))
        print(f"{year}: {seasons[-1][0].height:,} starts", flush=True)
    return [pl.concat(tables) for tables in zip(*seasons, strict=True)]


def report(tables: Sequence[pl.DataFrame], checked: dict) -> dict:
    past = [table.filter(pl.col("season").is_between(*HISTORY)) for table in tables]
    bids = tables[0].filter("no_hit_bid").sort("date").with_columns(pl.col("date").cast(pl.String))
    return {
        "made": date.today().isoformat(),
        "notice": NOTICE,
        "settings": {"bullpen_cost_runs": CHOICES.cost_runs, "batters_past_exit": CHOICES.cap,
                     "trained_on": list(baselines.TRAIN_YEARS)},
        "gate_1": {name: checked[name] for name in ("passed", "slope", "commit", "date")},
        "team_seasons": league(tables, value.TEAM_SEASON),
        "teams_2015_to_2025": league(past, ("pitteam",)),
        "late_no_hit_bids": bids.select("date", *hooks.KEYS, "pitches", *MEASURES).to_dicts(),
    }  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare every team with the average manager.")
    parser.add_argument("--rehearse", action="store_true", help="real 2022 starts, made-up exits")
    parser.add_argument("--draws", type=int, default=10, help="refits used for the ranges")
    args = parser.parse_args(argv)
    root, rng = data_dir(), np.random.default_rng(2026)
    if args.rehearse:
        tables = build(root, [REHEARSAL], args.draws, rng, made_up=True)
        teams = pl.DataFrame(league(tables, value.TEAM_SEASON))
        numbers = teams.select(pl.col(pl.Float64)).to_numpy()
        print(f"{teams.height} teams, unusable values: {(~np.isfinite(numbers)).sum()}")
        return 0
    checked = gate.result_file(root)
    if not checked.exists():
        raise SystemExit("Run Gate 1 first. No team result may be seen before it.")
    tables = build(root, range(FIRST, LAST + 1), args.draws, rng)
    found = report(tables, json.loads(checked.read_text(encoding="utf8")))
    tables[0].write_parquet(checked.parent / "starts.parquet")
    file = checked.parent / "league.json"
    file.write_text(json.dumps(found, indent=1), encoding="utf8")
    print(f"Saved {file}")
    return 0
