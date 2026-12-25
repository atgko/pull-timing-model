"""Who pulls starters earlier or later than the average manager would in the same spots?

Two things are fitted to one season at a time: the chance that a manager pulls his starter at each
decision point, and how many more batters a starter usually faces if he is left in. Together they
split each start into the manager's part and everything else.

Suppose the average manager pulls 30% of the time in some spot, and starters left in there face
five more batters. Leaving him in counts as 0.3 x 5 = 1.5 batters longer. Pulling him counts as
0.7 x 5 = 3.5 batters shorter. Added up over a start, that is batters longer than average. A rally
that forces a pull is mostly not counted, because the average manager would have pulled too.

It says who is early or late, never who is right. It uses no estimate of the reliever, the bullpen
cost or the pull point. A pitcher's usual pitch count is left out on purpose: it is partly his
manager's doing, so using it would hide the habit being measured.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import baselines, features, form, outcome, relief
from pull_timing.baselines import Array
from pull_timing.config import data_dir
from pull_timing.plays import SIDE
from pull_timing.results import load_results

KEYS = [*SIDE, "starter", "season"]
STATE = ["outs_pre", "on_1", "on_2", "on_3", "runs", "hits", "free_passes", "new_inning",
         "dh_used", "no_hitter"]  # fmt: skip
PITCH_BENDS = (60, 75, 90, 100)  # the chance of a pull may climb faster after each of these
LAST_INNINGS = 7
BLOWOUT = 5
RIDGE = 5.0


@dataclass(frozen=True)
class AverageManager:
    """What managers did as a group in one season."""

    center: Array
    scale: Array
    pull: Array  # log-odds of a pull
    stay: Array  # batters still to come if he is left in


def design(frame: pl.DataFrame) -> Array:
    """What a manager could see at each decision point."""
    pitches, faced, lead = pl.col("pitches"), pl.col("batters_faced"), pl.col("lead")
    fresh = pl.col("new_inning").cast(pl.Float64)
    late = (pl.col("inning") >= LAST_INNINGS).cast(pl.Float64)
    # Without a DH, a starter whose team trails is often lost to a pinch hitter.
    may_bat = (~pl.col("dh_used")).cast(pl.Float64)
    runners = pl.sum_horizontal(pl.col("on_1", "on_2", "on_3").cast(pl.Float64))
    columns = {
        "pitches": pitches / 10,
        **{f"past_{bend}": (pitches - bend).clip(0) / 10 for bend in PITCH_BENDS},
        "faced": faced, "third_time": faced >= 18, "fourth_time": faced >= 27,
        "fresh": fresh, "fresh_pitches": fresh * pitches / 10,
        "outs": pl.col("outs_pre").fill_null(1), "runners": runners, "late": late,
        "lead": lead.clip(-BLOWOUT, BLOWOUT), "margin": lead.abs().clip(0, BLOWOUT),
        "late_margin": late * lead.abs().clip(0, BLOWOUT),
        "may_bat": may_bat, "pinch_hit": may_bat * fresh * (lead <= 0),
        "runs": "runs", "hits": "hits", "free_passes": "free_passes", "day": "day",
        "runs_trouble": pl.col("runs") * runners,
        "no_hitter": "no_hitter", "late_no_hitter": late * pl.col("no_hitter"),
        "september": pl.col("date").dt.month() >= 9,
        "park": "park", "home": pl.col("vis_home") == 0, "lefty": pl.col("starter_hand") == "L",
        "slot": pl.col("lp") <= 4, "pen_rested": "pen_rested", "pen_rating": "pen_rating",
        "pen_tired": "bullpen_pitches_2d", "split": "starter_split",
        **{name: name for name in (*outcome.STARTER_COLUMNS, *relief.PEN)},
        **{f"{n}_{name}": f"next_{n}_{name}" for n in (1, 2, 3)
           for name in outcome.HITTER_COLUMNS[:4]},
        **{f"{n}_same": pl.col(f"next_{n}_bats") == pl.col("starter_hand") for n in (1, 2, 3)},
    }  # fmt: skip
    return frame.select(
        (pl.col(value) if isinstance(value, str) else value).cast(pl.Float64).alias(name)
        for name, value in columns.items()
    ).to_numpy()


def to_come(frame: pl.DataFrame) -> Array:
    """Batters each starter really went on to face, counting the one at the plate."""
    last = pl.col("pa_number").filter(~pl.col("pulled")).max().over(KEYS)
    return frame.select((last - pl.col("pa_number") + 1).fill_null(0)).to_series().to_numpy()


def fit(frame: pl.DataFrame) -> AverageManager:
    """frame holds real decision points only, up to and including the first batter after a pull."""
    raw = design(frame)
    center, scale = raw.mean(axis=0), raw.std(axis=0)
    # A column that never changes, such as the DH since 2022, becomes zero and drops out.
    scale = np.where(scale > 1e-9, scale, 1.0)
    columns = with_intercept((raw - center) / scale)
    pulled = frame["pulled"].to_numpy()
    penalty = np.full(columns.shape[1], RIDGE)
    penalty[0] = 0.0
    stayed = columns[~pulled]
    stay = np.linalg.solve(stayed.T @ stayed + np.diag(penalty), stayed.T @ to_come(frame)[~pulled])
    pull = baselines.fit_logistic(columns, pulled.astype(float), penalty=penalty)
    return AverageManager(center, scale, pull, stay)


def with_intercept(columns: Array) -> Array:
    return np.column_stack([np.ones(len(columns)), columns])


def expect(frame: pl.DataFrame, manager: AverageManager) -> tuple[Array, Array]:
    """The average manager's chance of a pull, and the batters to come if he does not."""
    columns = with_intercept((design(frame) - manager.center) / manager.scale)
    chance = 1 / (1 + np.exp(-columns @ manager.pull))
    return chance, np.maximum(1.0, columns @ manager.stay)


def batters_longer(frame: pl.DataFrame) -> pl.DataFrame:
    """Batters longer than the average manager that season, one row per start.

    frame needs the decision points, STATE, the day so far, and the columns from
    features.add_features, baselines.add_park and relief.add_pen.
    """
    seasons = []
    for _, season in frame.sort(*SIDE, "pa_number").group_by("season", maintain_order=True):
        chance, ahead = expect(season, fit(season))
        part = (chance - season["pulled"].to_numpy()) * ahead
        seasons.append(
            season.select(KEYS).with_columns(pl.Series("batters_longer", part))
            .group_by(KEYS).agg(pl.col("batters_longer").sum())
        )  # fmt: skip
    return pl.concat(seasons).sort(KEYS)


def check(frame: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Fit on half of each season's games and score the other half. Shows no team."""
    halves = []
    for _, season in frame.group_by("season", maintain_order=True):
        odd = pl.col("gid").rank("dense") % 2 == 1
        known, new = season.filter(odd), season.filter(~odd)
        chance, ahead = expect(new, fit(known))
        simple = baselines.fit_logistic(
            baselines.manager_design(known), known["pulled"].to_numpy().astype(float)
        )
        plain = 1 / (1 + np.exp(-baselines.manager_design(new) @ simple))
        halves.append(new.select("season", "pulled").with_columns(
            chance=pl.Series(chance), plain=pl.Series(plain), ahead=pl.Series(ahead),
            real=pl.Series(to_come(new)),
        ))  # fmt: skip
    scored = pl.concat(halves)

    def loss(name: str) -> pl.Expr:
        right = pl.when("pulled").then(pl.col(name)).otherwise(1 - pl.col(name))
        return -right.log().mean()

    fit_table = scored.group_by("season", maintain_order=True).agg(
        loss("plain").alias("pitch count and lead"), loss("chance").alias("average manager")
    )
    groups = (
        scored.with_columns(((pl.col("chance").rank("ordinal") - 1) * 10 // pl.len()).alias("tenth"))
        .group_by("tenth")
        .agg(
            pl.col("chance").mean().alias("expected_pulls"),
            pl.col("pulled").mean().alias("real_pulls"),
            pl.col("ahead").filter(~pl.col("pulled")).mean().alias("expected_to_come"),
            pl.col("real").filter(~pl.col("pulled")).mean().alias("real_to_come"),
        )
        .sort("tenth")
    )  # fmt: skip
    return fit_table, groups


def load_frame(root: Path) -> pl.DataFrame:
    """Every real decision point from 2015 to 2022, ready for the average manager."""
    first, last = baselines.TRAIN_YEARS
    columns = [*dict.fromkeys([*baselines.DECISION_COLUMNS, *STATE])]
    folder = root / "processed"
    decisions = pl.concat(
        pl.read_parquet(folder / "decisions" / f"{year}.parquet", columns=columns)
        for year in range(first, last + 1)
    ).filter(pl.col("gametype") == "regular", ~pl.any_horizontal(baselines.EXCLUDE))
    results = load_results(root, range(baselines.HISTORY_YEAR, last + 1))
    pen = pl.read_parquet(folder / "bullpen" / "games.parquet")
    frame = baselines.add_park(features.add_features(decisions, results, pen), results)
    pool = pl.read_parquet(folder / "bullpen" / "pool.parquet").filter(
        pl.col("season").is_between(first, last)
    )
    frame = relief.add_pen(frame, relief.pen_profile(pool, results))
    faced = form.starter_rows(results, first)
    return form.add_day(frame, faced, outcome.fit(faced, outcome.WITHOUT_DAY))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the average-manager model. Shows no team.")
    parser.parse_args(argv)
    with pl.Config(tbl_rows=12, tbl_width_chars=120, float_precision=3):
        for table in check(load_frame(data_dir())):
            print(table)
    return 0
