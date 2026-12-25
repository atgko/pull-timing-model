"""The main model: the chance of each result for the starter against the next three hitters.

A multinomial logit on Retrosheet data. Trained on 2015 to 2022 and scored on 2023. Later seasons
are held out and never loaded here. The rules for keeping or dropping features were written down
first, in docs/outcome-model-plan.md.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import baselines, features, multinomial
from pull_timing.baselines import POINTS, TRAIN_YEARS, TUNE_YEAR, Array
from pull_timing.config import data_dir
from pull_timing.decisions import ORDER_SIZE
from pull_timing.plays import KINDS, WOBA
from pull_timing.results import load_results

CHECK_YEARS = (2018, 2019, 2021, 2022)  # each predicted from earlier seasons only
WEIGHTS = np.array([0.0, 0.0, WOBA["unintentional_walk"], *[WOBA[k] for k in KINDS[3:]]])
PRIOR_PRECISION = 1.0
INTERCEPT_PRECISION = 0.01
USUAL_PITCHES = 75.0  # pitch counts are measured from here, in tens
AVERAGE_PEN = 0.31
SPLIT_UNIT = 0.01  # platoon splits are measured in units of 10 wOBA points

HITTER_COLUMNS = [*[f"batter_{name}" for name in features.COMPONENTS], "batter_split", "bats"]
STARTER_COLUMNS = [f"starter_{name}" for name in features.COMPONENTS]
LEVELS = [f"level_{kind}" for kind in KINDS[1:]]
CARRIED = [*STARTER_COLUMNS, *LEVELS, "starter_split", "starter_hand", "pen_rested", "pen_rating",
           "bullpen_pitches_2d"]  # fmt: skip


def core(rows: pl.DataFrame) -> dict[str, Array]:
    names = [*STARTER_COLUMNS, *HITTER_COLUMNS[:4], "pitcher_batting", "third_time"]
    return {name: rows[name].to_numpy() for name in names} | {
        "pitches": (rows["pitches_then"].to_numpy() - USUAL_PITCHES) / 10,
        "park": rows["park"].to_numpy() / SPLIT_UNIT,
        "home_batting": rows["home_batting"].to_numpy(),
    }


def handedness(rows: pl.DataFrame) -> dict[str, Array]:
    """Which hands meet, and how each player's own split differs from the usual one."""
    same = (rows["bats"] == rows["starter_hand"]).to_numpy().astype(float)
    lefty = (rows["starter_hand"] == "L").to_numpy().astype(float)
    sign = np.where(same == 1, 1.0, -1.0) / SPLIT_UNIT
    return {
        "same_hand": same,
        "lefty_starter": lefty,
        "both_left": same * lefty,
        "starter_split": sign * rows["starter_split"].to_numpy(),
        "batter_split": sign * rows["batter_split"].to_numpy(),
    }


def bullpen(rows: pl.DataFrame) -> dict[str, Array]:
    """The state of the bullpen, which may say why the starter was left in."""
    return {
        "pen_rested": rows["pen_rested"].to_numpy() / 5,
        "pen_rating": (rows["pen_rating"].to_numpy() - AVERAGE_PEN) / SPLIT_UNIT,
        "bullpen_pitches_2d": rows["bullpen_pitches_2d"].to_numpy() / 50,
    }


def day_so_far(rows: pl.DataFrame) -> dict[str, Array]:
    """How the starter's day has gone against expectation. See form.add_day."""
    return {"day": rows["day"].to_numpy() / SPLIT_UNIT}


Block = Callable[[pl.DataFrame], dict[str, Array]]
VERSIONS: dict[str, tuple[Block, ...]] = {
    "core": (core,),
    "with handedness": (core, handedness),
    "with bullpen": (core, bullpen),
}
WITHOUT_DAY = VERSIONS["with handedness"]  # relievers, and what is expected of a starter
WITH_DAY = (*WITHOUT_DAY, day_so_far)  # the starter model


@dataclass(frozen=True)
class Model:
    blocks: tuple[Block, ...]
    names: tuple[str, ...]
    fitted: multinomial.Fit


def design_matrix(rows: pl.DataFrame, blocks: Sequence[Block]) -> tuple[Array, tuple[str, ...]]:
    """One intercept per lineup slot, then the blocks' columns."""
    columns = {name: values for block in blocks for name, values in block(rows).items()}
    slots = np.eye(ORDER_SIZE)[rows["slot"].to_numpy()]
    names = (*[f"slot_{slot + 1}" for slot in range(ORDER_SIZE)], *columns)
    return np.column_stack([slots, *columns.values()]), names


def outcomes(rows: pl.DataFrame) -> Array:
    return rows["kind"].replace_strict({k: i for i, k in enumerate(KINDS)}, return_dtype=pl.Int64
                                       ).to_numpy()  # fmt: skip


def fit(rows: pl.DataFrame, blocks: Sequence[Block], weights: Array | None = None,
        start: Array | None = None) -> Model:  # fmt: skip
    """Fit on the batter at hand. The league level enters as a known starting point."""
    now = rows.filter(pl.col("step") == 0)
    design, names = design_matrix(now, blocks)
    precision = np.full((design.shape[1], len(KINDS) - 1), PRIOR_PRECISION)
    precision[:ORDER_SIZE] = INTERCEPT_PRECISION
    fitted = multinomial.fit(
        design, outcomes(now), precision, weights, start, now.select(LEVELS).to_numpy()
    )
    return Model(tuple(blocks), names, fitted)


def predict(rows: pl.DataFrame, model: Model) -> Array:
    """The chance of each result, one row per upcoming batter."""
    design, _ = design_matrix(rows, model.blocks)
    return multinomial.probabilities(
        design, model.fitted.coefficients, rows.select(LEVELS).to_numpy()
    )


def log_loss(rows: pl.DataFrame, chances: Array) -> Array:
    return -np.log(chances[np.arange(rows.height), outcomes(rows)])


def load_rows(root: Path, last: int = TUNE_YEAR) -> pl.DataFrame:
    """Window rows from 2015 on, with every baseline and model input.

    Stops at 2023. Only gate.py may ask for later seasons, and only once.
    """
    from pull_timing import form  # form uses this module, so it cannot be imported at the top

    decisions, pitching, batting = baselines.load_inputs(root, last)
    results = load_results(root, range(baselines.HISTORY_YEAR, last + 1))
    pen = pl.read_parquet(root / "processed" / "bullpen" / "games.parquet")
    frame = baselines.add_park(baselines.add_talent(decisions, pitching, batting), results)
    frame = features.add_features(frame, results, pen)
    frame = frame.filter(~pl.any_horizontal(baselines.EXCLUDE))
    train = frame.filter(pl.col("season").is_between(*TRAIN_YEARS))
    manager = baselines.fit_logistic(
        baselines.manager_design(train), train["pulled"].to_numpy().astype(float)
    )
    rows = baselines.stack_window(frame, manager, HITTER_COLUMNS, CARRIED)
    faced = form.starter_rows(results, TRAIN_YEARS[0])
    expected = fit(faced.filter(pl.col("season") <= TRAIN_YEARS[1]), WITHOUT_DAY)
    return form.add_day(rows, faced, expected)


def split_years(rows: pl.DataFrame, year: int) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Seasons before a year to train on, and that year to score."""
    return rows.filter(pl.col("season") < year), rows.filter(pl.col("season") == year)


def trial(rows: pl.DataFrame, years: Sequence[int]) -> pl.DataFrame:
    """Log loss gain from adding each block to the core model, in thousandths per batter."""
    gains = {name: [] for name in VERSIONS if name != "core"}
    pitchers = []
    for year in years:
        train, test = split_years(rows, year)
        reference = log_loss(test, predict(test, fit(train, VERSIONS["core"])))
        pitchers.append(test["starter"])
        for name, found in gains.items():
            loss = log_loss(test, predict(test, fit(train, VERSIONS[name])))
            found.append(reference - loss)
    clusters = pl.concat(pitchers)
    table = []
    for name, found in gains.items():
        gain = np.concatenate(found)
        mean, error = baselines.paired_difference(-gain, np.zeros(len(gain)), clusters)
        table.append(
            {
                "block": name,
                "gain": mean * 1000,
                "gain_se": error * 1000,
                **{str(y): g.mean() * 1000 for y, g in zip(years, found, strict=True)},
            }
        )
    return pl.DataFrame(table)  # fmt: skip


def against_baselines(train: pl.DataFrame, test: pl.DataFrame, chances: Array) -> pl.DataFrame:
    """The model's gain in squared wOBA error over each baseline, and its calibration slope."""
    windows = baselines.window_errors(test, chances @ WEIGHTS)
    slope, slope_se = baselines.calibration_slope(windows)
    rows = []
    for name, extra in baselines.BASELINES.items():
        beta, _ = baselines.fit_linear(train, extra)
        other = baselines.window_errors(test, baselines.predict_linear(test, extra, beta))
        gain, gain_se = baselines.paired_difference(
            windows["error"].to_numpy(), other["error"].to_numpy(), windows["starter"]
        )
        rows.append({
            "baseline": name, "baseline_error": other["error"].mean() * POINTS,
            "model_error": windows["error"].mean() * POINTS, "gain": gain * POINTS,
            "gain_se": gain_se * POINTS, "slope": slope, "slope_se": slope_se,
        })  # fmt: skip
    return pl.DataFrame(rows)


def deciles(windows: pl.DataFrame) -> pl.DataFrame:
    """Predicted and actual wOBA per batter in ten equal groups of predictions."""
    each = pl.col("predicted") / pl.col("n")
    return (
        windows.with_columns(((each.rank("ordinal") - 1) * 10 // pl.len()).alias("group"))
        .group_by("group")
        .agg(
            (pl.col("predicted").sum() / pl.col("n").sum()).alias("predicted_woba"),
            (pl.col("actual").sum() / pl.col("n").sum()).alias("actual_woba"),
            pl.len().alias("windows"),
        )
        .sort("group")
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fit the outcome model and score it on 2023.")
    parser.add_argument("--trial", action="store_true", help="test each block of features")
    args = parser.parse_args(argv)
    rows = load_rows(data_dir())
    with pl.Config(tbl_cols=12, tbl_width_chars=160, float_precision=3):
        if args.trial:
            print(trial(rows, CHECK_YEARS), trial(rows, (TUNE_YEAR,)))
            return 0
        train, test = split_years(rows, TUNE_YEAR)
        chances = predict(test, fit(train, WITH_DAY))
        print(against_baselines(train, test, chances))
        print(deciles(baselines.window_errors(test, chances @ WEIGHTS)))
    return 0
