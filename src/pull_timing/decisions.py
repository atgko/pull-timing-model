"""Build the decision-point dataset: every moment a manager could have pulled the starter.

A decision point is a plate appearance from the start of the starter's second time through the
order until he leaves. The last row of a start that ended in a pull is the first batter the
reliever faced. Everything is known before the batter steps in, except columns named out_,
which hold results and must never be model inputs, and columns named flag_, which are only for
choosing which starts to include.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path

import polars as pl

from pull_timing.config import data_dir
from pull_timing.plays import (
    LINEUP,
    SIDE,
    clean_plays,
    pitching_lines,
    plate_appearances,
    read_ejections,
    read_table,
)  # fmt: skip

FIRST_YEAR, LAST_YEAR = 2015, 2026
ORDER_SIZE = 9
WINDOW = 3
USUAL_STARTS = 5  # recent starts that define a pitcher's usual pitch count
SHORT_EXIT_BATTERS = 18
LONG_ABSENCE_DAYS = 20
OPENER_PITCHES = 45
RECENT_OUTINGS = 5  # outings that show whether a starter is really a reliever
STRETCHED_OUT = 60  # pitches in a recent outing that make a reliever ready to start
SEVEN_INNING_YEARS = (2020, 2021)  # doubleheader games were scheduled for seven innings


def add_starter_state(appearances: pl.DataFrame) -> pl.DataFrame:
    """The starter's line so far. Running totals leave out the current plate appearance."""

    def before(column: str) -> pl.Expr:
        value = pl.col(column).cast(pl.Int64)
        return value.cum_sum().over(SIDE) - value

    return appearances.with_columns(
        pl.col("pitcher").first().over(SIDE).alias("starter"),
        before("out_pitches").alias("pitches"),
        before("out_finished").alias("batters_faced"),
        before("out_hits").alias("hits"),
        before("out_free_passes").alias("free_passes"),
        before("out_runs").alias("runs"),
        before("out_outs").alias("outs_recorded"),
    ).with_columns(
        (pl.col("pitcher") != pl.col("starter")).alias("pulled"),
        (pl.col("batters_faced") // ORDER_SIZE + 1).alias("time_through"),
        pl.when(pl.col("vis_home") == 0).then(pl.col("score_h") - pl.col("score_v"))
        .otherwise(pl.col("score_v") - pl.col("score_h")).alias("lead"),
        (pl.col("inning") != pl.col("inning").shift(1).over(SIDE)).fill_null(True)
        .alias("new_inning"),
    )  # fmt: skip


def add_window(appearances: pl.DataFrame) -> pl.DataFrame:
    """Results over the next three batters, or to the end of the half-inning if sooner."""
    half = [*SIDE, "inning"]
    ahead = range(WINDOW)
    woba = [pl.col("out_woba").shift(-step).over(half) for step in ahead]
    by_starter = [
        (pl.col("out_last_pitcher") == pl.col("starter")).shift(-step).over(half) for step in ahead
    ]
    return appearances.with_columns(
        pl.sum_horizontal(woba).alias("out_window_woba"),
        pl.sum_horizontal(w.is_not_null() for w in woba).alias("out_window_batters"),
        pl.all_horizontal(b.fill_null(True) for b in by_starter).alias("out_window_all_starter"),
    )


def add_upcoming(appearances: pl.DataFrame, bats: pl.DataFrame, throws: pl.DataFrame
                 ) -> pl.DataFrame:  # fmt: skip
    """The next three scheduled hitters and how many share the starter's hand.

    Uses the lineup from the batting team's previous plate appearance, because a pinch hitter
    sent up after the pitching change was not known when the manager decided.
    """
    known = [pl.col(slot).shift(1).over(SIDE).fill_null(pl.col(slot)) for slot in LINEUP]
    frame = appearances.with_columns(pl.concat_list(known).alias("known_lineup")).join(
        throws, left_on="starter", right_on="id", how="left"
    ).rename({"throw": "starter_hand"})  # fmt: skip
    for step in range(WINDOW):
        name = f"next_{step + 1}"
        slot = (pl.col("lp") - 1 + step) % ORDER_SIZE
        frame = (
            frame.with_columns(pl.col("known_lineup").list.get(slot).alias(name))
            .join(bats, left_on=name, right_on="id", how="left")
            .rename({"bat": f"{name}_bats"})
        )
    same = [
        (pl.col(f"next_{step + 1}_bats") == pl.col("starter_hand")).cast(pl.Int64)
        for step in range(WINDOW)
    ]
    return frame.with_columns(pl.sum_horizontal(same).alias("same_hand_next_3")).drop(LINEUP)


def pitcher_history(lines: pl.DataFrame) -> pl.DataFrame:
    """Each start's rest and workload before it, plus the next outing, used only for flags."""
    ordered = lines.sort("date", "gid").with_columns((pl.col("order") == 1).alias("started"))
    season_end = ordered.group_by("pitteam").agg(pl.col("date").max().alias("team_last"))
    outings = ordered.with_columns(
        (pl.col("date") - pl.col("date").shift(1).over("pitcher")).dt.total_days()
        .alias("days_rest"),
        pl.col("pitches").shift(1).cum_max().over("pitcher").alias("season_high"),
        pl.col("date").shift(-1).over("pitcher").alias("next_date"),
        pl.col("batters").shift(-1).over("gid", "pitteam", order_by="order")
        .alias("second_batters"),
        (~pl.col("started")).cast(pl.Float64).shift(1)
        .rolling_mean(RECENT_OUTINGS, min_samples=1).over("pitcher").alias("relief_share"),
        pl.col("pitches").shift(1).rolling_max(RECENT_OUTINGS, min_samples=1).over("pitcher")
        .alias("recent_high"),
    )  # fmt: skip
    starts = outings.filter("started").with_columns(
        pl.col("pitches").shift(1).rolling_mean(USUAL_STARTS, min_samples=1).over("pitcher")
        .alias("usual_pitches"),
        pl.int_range(pl.len()).over("pitcher").alias("starts_before"),
    )  # fmt: skip
    away = pl.coalesce("next_date", "team_last") - pl.col("date")
    return starts.join(season_end, on="pitteam").select(
        *SIDE, "days_rest", "season_high", "usual_pitches", "starts_before",
        ((pl.col("batters") < SHORT_EXIT_BATTERS)
         & (away >= timedelta(days=LONG_ABSENCE_DAYS))).alias("flag_long_absence"),
        ((pl.col("pitches") <= OPENER_PITCHES)
         & (pl.col("second_batters") > pl.col("batters"))).fill_null(False).alias("flag_opener"),
        # A reliever starting on a bullpen day. His exit was planned before the game.
        ((pl.col("relief_share") > 0.5) & (pl.col("recent_high") < STRETCHED_OUT))
        .fill_null(False).alias("flag_bullpen_day"),
    )  # fmt: skip


def bullpen_use(lines: pl.DataFrame) -> pl.DataFrame:
    """Relief pitches thrown by each team shortly before each game."""
    # The game ID ends in the date and game number, so it orders doubleheader games.
    games = lines.select(*SIDE, "date").unique().with_columns(pl.col("gid").str.slice(3).alias("k"))
    relief = (
        lines.filter(pl.col("order") > 1)
        .group_by(*SIDE, "date")
        .agg(pl.col("pitches").sum().alias("thrown"), pl.len().alias("arms"))
        .with_columns(pl.col("gid").str.slice(3).alias("k"))
    )
    gap = (pl.col("date") - pl.col("date_past")).dt.total_days()
    earlier = games.join(relief, on="pitteam", suffix="_past").filter(
        pl.col("k_past") < pl.col("k"), gap <= 3
    )
    totals = earlier.group_by(SIDE).agg(
        pl.col("thrown").filter(gap <= 1).sum().alias("bullpen_pitches_1d"),
        pl.col("thrown").filter(gap <= 2).sum().alias("bullpen_pitches_2d"),
        pl.col("thrown").sum().alias("bullpen_pitches_3d"),
        pl.col("arms").filter(gap <= 1).sum().alias("bullpen_arms_1d"),
    )
    return games.select(SIDE).join(totals, on=SIDE, how="left").with_columns(
        pl.col("^bullpen_.*$").fill_null(0)
    )  # fmt: skip


def select_decisions(appearances: pl.DataFrame) -> pl.DataFrame:
    """Second time through onward, up to and including the first batter after a pull."""
    pulls_before = pl.col("pulled").cast(pl.Int64).cum_sum().over(SIDE) - pl.col("pulled")
    exited_mid_batter = (
        (pl.col("pitcher") == pl.col("starter")) & (pl.col("out_last_pitcher") != pl.col("starter"))
    ).any().over(SIDE)  # fmt: skip
    return appearances.with_columns(
        exited_mid_batter.alias("flag_mid_batter_exit"),
        # The starter left because play stopped, not because the manager chose to pull him.
        (pl.col("pulled") & pl.col("resumed") & ~pl.col("resumed").shift(1).over(SIDE))
        .fill_null(False)
        .any()
        .over(SIDE)
        .alias("flag_suspended_exit"),
    ).filter(pulls_before == 0, pl.col("batters_faced") >= ORDER_SIZE)


def flag_ejections(decisions: pl.DataFrame, ejections: pl.DataFrame) -> pl.DataFrame:
    """Mark starts that ended because the starter was thrown out, not because he was pulled.

    A starter thrown out later, from the dugout, was already pulled, so the inning must match
    his last decision point or the one before it.
    """
    thrown_out = ejections.rename({"person": "starter"}).unique(["gid", "starter"])
    last = pl.col("inning").max().over(SIDE)
    ended_then = (pl.col("ejected_in") == -1) | (last - pl.col("ejected_in")).is_between(0, 1)
    ended_by_pull = pl.col("pulled").any().over(SIDE)
    return (
        decisions.join(thrown_out, on=["gid", "starter"], how="left")
        .with_columns((ended_then & ended_by_pull).fill_null(False).alias("flag_ejected"))
        .drop("ejected_in")
    )


def build_season(root: Path, year: int) -> pl.DataFrame:
    plays = clean_plays(read_table(root, year, "plays"))
    players = read_table(root, year, "allplayers").unique("id")
    lines = pitching_lines(plays)
    seven = (pl.col("number") != "0") & (year in SEVEN_INNING_YEARS) & (
        pl.col("gametype") == "regular")  # fmt: skip
    games = read_table(root, year, "gameinfo").select(
        "gid", "site", (pl.col("usedh") == "true").alias("dh_used"),
        pl.when(seven).then(7).otherwise(9).alias("scheduled_innings"),
    )  # fmt: skip
    state = add_window(add_starter_state(plate_appearances(plays)))
    frame = add_upcoming(state, players.select("id", "bat"), players.select("id", "throw"))
    return (
        flag_ejections(select_decisions(frame), read_ejections(root))
        .join(pitcher_history(lines), on=SIDE, how="left")
        .join(bullpen_use(lines), on=SIDE, how="left")
        .join(games, on="gid", how="left")
        .with_columns(
            pl.lit(year).alias("season"),
            (pl.col("inning") > pl.col("scheduled_innings")).alias("flag_extra_innings"),
            (pl.col("hits") == 0).alias("no_hitter"),
        )
        .drop("resumed", "bathand", "pithand")
        .sort("date", "gid", "pitteam", "pa_number")
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the decision-point dataset.")
    parser.add_argument("--first", type=int, default=FIRST_YEAR)
    parser.add_argument("--last", type=int, default=LAST_YEAR)
    args = parser.parse_args(argv)
    root = data_dir()
    folder = root / "processed" / "decisions"
    folder.mkdir(parents=True, exist_ok=True)
    for year in range(args.first, args.last + 1):
        frame = build_season(root, year)
        frame.write_parquet(folder / f"{year}.parquet")
        starts = frame.select(SIDE).n_unique()
        print(f"{year}: {frame.height:,} decision points, {starts:,} starts, "
              f"{frame['pulled'].sum():,} pulls")  # fmt: skip
    return 0
