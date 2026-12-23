"""Simple predictions of the starter's next three batters, for the model to beat.

"Pull at 100 pitches" and "pull the third time through" are rules, not predictions. Each becomes
one by adding a single step to player talent. Every baseline also knows the lineup slot, the park
and who is at home: without the slot, the third time through looks costly partly because it starts
with the best hitters. The manager baseline adds a score from pitch count and lead, fitted to when
managers really pulled.

Trained on 2015 to 2022 and scored on 2023. Later seasons are held out and never loaded here.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import relievers, talent
from pull_timing.config import data_dir
from pull_timing.decisions import ORDER_SIZE, WINDOW
from pull_timing.features import park_factors
from pull_timing.plays import SIDE, clean_plays, plate_appearances, read_table
from pull_timing.results import load_results

Array = np.ndarray
HISTORY_YEAR = 2014
TRAIN_YEARS = (2015, 2022)
TUNE_YEAR = 2023
PITCH_LIMIT = 100
THIRD_TIME = 18  # batters faced before the third time through begins
POINTS = 1000  # wOBA points

# Chosen on 2016 to 2022 by predicting each player's next game. See talent.tune().
STARTER_SHRINKAGE, STARTER_DECAY = 300.0, 0.55
BATTER_SHRINKAGE, BATTER_DECAY = 300.0, 0.7

EXCLUDE = ["flag_opener", "flag_long_absence", "flag_mid_batter_exit", "flag_suspended_exit",
           "flag_ejected", "flag_extra_innings", "flag_bullpen_day"]  # fmt: skip
KNOWN = ["starter_gap", "batter_gap", "pitcher_batting", "park", "home_batting"]
DECISION_COLUMNS = [
    "season", "date", "gametype", *SIDE, "pa_number", "site", "vis_home", "lp", "inning", "starter",
    "starter_hand", "pulled", "pitches", "batters_faced", "lead", "bullpen_pitches_2d", "out_woba",
    "out_kind", *[f"next_{n}{end}" for n in (1, 2, 3) for end in ("", "_bats")], *EXCLUDE,
]  # fmt: skip
BASELINES = {
    "talent only": [],
    "100 pitches": ["past_limit"],
    "third time through": ["third_time"],
    "manager": ["manager_score"],
}


def load_batting(root: Path, year: int) -> pl.DataFrame:
    """One row per batter per game. The role is true for pitchers taking their turn at bat."""
    plays = clean_plays(read_table(root, year, "plays"))
    roles = plays.group_by(pl.col("batter").alias("player")).agg(
        ((pl.col("bat_f") == "1").mean() > 0.5).alias("role")
    )
    return (
        plate_appearances(plays)
        .drop_nulls("out_woba")
        .group_by("gid", "date", pl.col("batter").alias("player"))
        .agg(pl.col("out_woba").sum().alias("woba_sum"), pl.len().cast(pl.Float64).alias("n"))
        .join(roles, on="player")
        .with_columns(pl.lit(year).alias("season"))
    )


def add_talent(decisions: pl.DataFrame, pitching: pl.DataFrame, batting: pl.DataFrame
               ) -> pl.DataFrame:  # fmt: skip
    """Add how far the starter and each of the next three hitters are from average."""
    starters = (
        decisions.select("season", "date", pl.col("starter").alias("player")).unique()
        .with_columns(pl.lit(False).alias("role"))
    )  # fmt: skip
    rated = talent.rate(
        starters, relievers.as_players(pitching), STARTER_SHRINKAGE, STARTER_DECAY
    ).select("date", pl.col("player").alias("starter"), "level",
             (pl.col("rating") - pl.col("level")).alias("starter_gap"))  # fmt: skip
    frame = decisions.join(rated, on=["date", "starter"], how="left")

    names = [f"next_{step + 1}" for step in range(WINDOW)]
    threw = pitching.select("season", pl.col("pitcher").alias("player")).unique()
    hitters = (
        pl.concat(decisions.select("season", "date", pl.col(name).alias("player")) for name in names)
        .unique()
        .join(batting.select("season", "player", "role").unique(), on=["season", "player"],
              how="left")
        .join(threw.with_columns(pl.lit(True).alias("threw")), on=["season", "player"], how="left")
        # Someone who never batted that season is a pitcher if he pitched.
        .with_columns(pl.coalesce("role", "threw", pl.lit(False)).alias("role"))
        .drop("threw")
    )  # fmt: skip
    hitter_level = pl.col("level").filter(~pl.col("role")).first().over("date")
    hitters = talent.rate(hitters, batting, BATTER_SHRINKAGE, BATTER_DECAY).select(
        "date",
        "player",
        (pl.col("rating") - hitter_level).alias("gap"),
        pl.col("role").cast(pl.Float64).alias("pitcher"),
    )
    for name in names:
        frame = frame.join(
            hitters.rename({"player": name, "gap": f"{name}_gap", "pitcher": f"{name}_pitcher"}),
            on=["date", name],
            how="left",
        )
    return frame


def fit_logistic(design: Array, happened: Array, steps: int = 25,
                 penalty: Array | float = 0.0) -> Array:  # fmt: skip
    """Maximum likelihood by Newton's method. penalty pulls each coefficient toward zero."""
    pull = np.broadcast_to(penalty, design.shape[1])
    beta = np.zeros(design.shape[1])
    for _ in range(steps):
        chance = 1 / (1 + np.exp(-design @ beta))
        weight = chance * (1 - chance)
        change = np.linalg.solve(
            design.T @ (design * weight[:, None]) + np.diag(pull),
            design.T @ (happened - chance) - pull * beta,
        )
        beta = beta + change
        if np.abs(change).max() < 1e-8:
            return beta
    raise RuntimeError("the manager model did not converge")


def manager_design(frame: pl.DataFrame) -> Array:
    return np.column_stack(
        [np.ones(frame.height), frame["pitches"].to_numpy() / 10, frame["lead"].to_numpy()]
    )


def stack_window(frame: pl.DataFrame, manager: Array, per_hitter: Sequence[str] = (),
                 others: Sequence[str] = ()) -> pl.DataFrame:  # fmt: skip
    """One row per decision point per batter ahead that the starter went on to face.

    Everything but the result is as expected at the decision: scheduled hitters, and pitch count
    moved on by the starter's own pitches per batter so far. If he is pulled inside the window,
    the batters he did face still count, because dropping them would hide his worst windows.
    per_hitter names columns stored as next_1_name and so on. others names columns to carry along.
    """
    ahead = look_ahead(frame.filter(~pl.col("pulled")), manager, per_hitter)
    return ahead.drop_nulls("actual").select(
        "season", *SIDE, "pa_number", "starter", "step", "slot", "level", "actual", "starter_gap",
        "batter_gap", "pitcher_batting", "past_limit", "third_time", "manager_score", "kind",
        "pitches_then", "home_batting", "park", *per_hitter, *others,
    )  # fmt: skip


def look_ahead(frame: pl.DataFrame, manager: Array, per_hitter: Sequence[str]) -> pl.DataFrame:
    """Each decision point repeated for the next three hitters, as expected at the decision."""
    stayed = frame.sort(*SIDE, "pa_number")
    pace = pl.col("pitches") / pl.col("batters_faced")
    steps = []
    for step in range(WINDOW):
        pitches = pl.col("pitches") + step * pace
        steps.append(
            stayed.with_columns(
                pl.col("out_woba").shift(-step).over(*SIDE, "inning").alias("actual"),
                pl.col("out_kind").shift(-step).over(*SIDE, "inning").alias("kind"),
                pl.col(f"next_{step + 1}_gap").alias("batter_gap"),
                *[pl.col(f"next_{step + 1}_{name}").alias(name) for name in per_hitter],
                pitches.alias("pitches_then"),
                (pl.col("vis_home") == 1).cast(pl.Float64).alias("home_batting"),
                pl.col(f"next_{step + 1}_pitcher").alias("pitcher_batting"),
                (pitches >= PITCH_LIMIT).cast(pl.Float64).alias("past_limit"),
                (pl.col("batters_faced") + step >= THIRD_TIME).cast(pl.Float64)
                .alias("third_time"),
                (manager[0] + manager[1] * pitches / 10 + manager[2] * pl.col("lead"))
                .alias("manager_score"),
                ((pl.col("lp") - 1 + step) % ORDER_SIZE).alias("slot"),
                pl.lit(step).alias("step"),
            )
        )  # fmt: skip
    return pl.concat(steps)


def design_matrix(rows: pl.DataFrame, extra: Sequence[str]) -> Array:
    columns = [rows[name].to_numpy() for name in (*KNOWN, *extra)]
    slots = np.eye(ORDER_SIZE)[rows["slot"].to_numpy()]  # one intercept per lineup slot
    return np.column_stack([slots, *columns])


def cluster_sum(values: Array, groups: Array) -> Array:
    total = np.zeros((groups.max() + 1, *values.shape[1:]))
    np.add.at(total, groups, values)
    return total


def codes(values: pl.Series) -> Array:
    return values.rank("dense").to_numpy().astype(int) - 1


def fit_linear(rows: pl.DataFrame, extra: Sequence[str]) -> tuple[Array, Array]:
    """Least squares on the batter at hand, with standard errors clustered by pitcher."""
    now = rows.filter(pl.col("step") == 0)
    design = design_matrix(now, extra)
    target = (now["actual"] - now["level"]).to_numpy()
    inverse = np.linalg.inv(design.T @ design)
    beta = inverse @ design.T @ target
    scores = cluster_sum(design * (target - design @ beta)[:, None], codes(now["starter"]))
    return beta, np.sqrt(np.diag(inverse @ (scores.T @ scores) @ inverse))


def window_errors(rows: pl.DataFrame, predicted: Array) -> pl.DataFrame:
    """Each window's squared error per batter, weighted by batters, with actual and predicted."""
    return (
        rows.with_columns(pl.Series("predicted", predicted))
        .group_by(*SIDE, "pa_number", "starter")
        .agg(pl.col("actual", "predicted").sum(), pl.len().alias("n"))
        .sort(*SIDE, "pa_number")
        .with_columns(((pl.col("actual") - pl.col("predicted")) ** 2 / pl.col("n")).alias("error"))
    )


def predict_linear(rows: pl.DataFrame, extra: Sequence[str], beta: Array) -> Array:
    return rows["level"].to_numpy() + design_matrix(rows, extra) @ beta


def paired_difference(errors: Array, reference: Array, pitchers: pl.Series) -> tuple[float, float]:
    """Mean improvement over the reference and its standard error, clustered by pitcher."""
    gain = reference - errors
    totals = cluster_sum(gain - gain.mean(), codes(pitchers))
    return float(gain.mean()), float(np.sqrt((totals**2).sum()) / len(gain))


def calibration_slope(windows: pl.DataFrame) -> tuple[float, float]:
    """Slope of actual on predicted wOBA per batter, and its error clustered by pitcher."""
    count = windows["n"].to_numpy()
    actual, predicted = (windows[name].to_numpy() / count for name in ("actual", "predicted"))
    design = np.column_stack([np.ones(len(count)), predicted])
    inverse = np.linalg.inv(design.T @ (design * count[:, None]))
    beta = inverse @ design.T @ (count * actual)
    scores = design * (count * (actual - design @ beta))[:, None]
    totals = cluster_sum(scores, codes(windows["starter"]))
    return float(beta[1]), float(np.sqrt((inverse @ (totals.T @ totals) @ inverse)[1, 1]))


def compare(train: pl.DataFrame, test: pl.DataFrame) -> pl.DataFrame:
    """Fit every baseline on train, score it on test and compare it with talent only."""
    rows, reference = [], None
    for name, extra in BASELINES.items():
        beta, se = fit_linear(train, extra)
        windows = window_errors(test, predict_linear(test, extra, beta))
        errors = windows["error"].to_numpy()
        reference = errors if reference is None else reference
        gain, gain_se = paired_difference(errors, reference, windows["starter"])
        slope, slope_se = calibration_slope(windows)
        rows.append({
            "baseline": name, "error": errors.mean() * POINTS, "gain": gain * POINTS,
            "gain_se": gain_se * POINTS, "slope": slope, "slope_se": slope_se,
            "effect": beta[-1] * POINTS if extra else None,
            "effect_se": se[-1] * POINTS if extra else None,
        })  # fmt: skip
    return pl.DataFrame(rows)


def manager_report(frame: pl.DataFrame, beta: Array) -> dict[str, float]:
    """How well pitch count and lead pick out real pulls."""
    score = manager_design(frame) @ beta
    pulled = frame["pulled"].to_numpy()
    ranks = pl.Series(score).rank().to_numpy()
    yes, no = pulled.sum(), (~pulled).sum()
    return {
        "right": float(((score > 0) == pulled).mean()),
        "always_stay_right": float((~pulled).mean()),
        "auc": float((ranks[pulled].sum() - yes * (yes + 1) / 2) / (yes * no)),
    }


def add_park(frame: pl.DataFrame, results: pl.DataFrame) -> pl.DataFrame:
    """Add wOBA the park usually adds, from earlier seasons. Unknown parks count as average."""
    parks = park_factors(results, sorted(frame["season"].unique()))
    return frame.join(parks, on=["season", "site"], how="left").with_columns(
        pl.col("park").fill_null(0.0)
    )


def load_inputs(root: Path, last: int = TUNE_YEAR
                ) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:  # fmt: skip
    years = range(TRAIN_YEARS[0], last + 1)
    history = range(HISTORY_YEAR, last + 1)
    folder = root / "processed" / "decisions"
    decisions = pl.concat(
        pl.read_parquet(folder / f"{year}.parquet", columns=DECISION_COLUMNS) for year in years
    )
    pitching = pl.concat(relievers.load_outings(root, year) for year in history)
    batting = pl.concat(load_batting(root, year) for year in history)
    return decisions.filter(pl.col("gametype") == "regular"), pitching, batting


def tune_talent(pitching: pl.DataFrame, batting: pl.DataFrame) -> None:
    last = pl.col("season") <= talent.TUNING_YEARS[1]
    decays = (0.55, 0.7, 0.85, 1.0)
    starts = relievers.as_players(pitching.filter(last))
    print("starters", talent.tune(starts, False, (100, 200, 300, 400, 600, 900), decays).head(8))
    print("batters", talent.tune(batting.filter(last), False, (100, 200, 300, 400, 600), decays)
          .head(8))  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fit the baselines and score them on 2023.")
    parser.add_argument("--tune", action="store_true", help="compare talent settings and stop")
    parser.add_argument("--keep-flagged", action="store_true",
                        help="include openers, likely injuries and other flagged starts")  # fmt: skip
    args = parser.parse_args(argv)
    decisions, pitching, batting = load_inputs(data_dir())
    if args.tune:
        tune_talent(pitching, batting)
        return 0
    results = load_results(data_dir(), range(HISTORY_YEAR, TUNE_YEAR + 1))
    frame = add_park(add_talent(decisions, pitching, batting), results)
    if not args.keep_flagged:
        frame = frame.filter(~pl.any_horizontal(EXCLUDE))
    is_train = pl.col("season").is_between(*TRAIN_YEARS)
    train, test = frame.filter(is_train), frame.filter(pl.col("season") == TUNE_YEAR)
    manager = fit_logistic(manager_design(train), train["pulled"].to_numpy().astype(float))
    table = compare(stack_window(train, manager), stack_window(test, manager))
    with pl.Config(tbl_cols=10, tbl_width_chars=140, float_precision=3):
        print(table)
    print({name: round(value, 4) for name, value in manager_report(test, manager).items()})
    return 0
