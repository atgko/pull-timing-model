"""Rate relievers and work out who was rested before each game.

Ratings and rest use only earlier dates. A rating is the wOBA a reliever would be expected to
allow, pulled toward the average reliever when there is little evidence.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import polars as pl

from pull_timing import talent
from pull_timing.config import data_dir
from pull_timing.plays import SIDE, clean_plays, pitching_lines, plate_appearances, read_table
from pull_timing.retrosheet import FIRST_YEAR, LAST_YEAR

# Chosen on 2016 to 2022 by predicting each reliever's next outing. See tune().
SHRINKAGE = 300.0  # plate appearances of average performance mixed into every rating
SEASON_DECAY = 0.55  # weight kept by evidence each time a season passes

# From 2015 to 2022 use: 91% of relievers used had also pitched in the previous 7 days, and
# managers' use of a reliever falls steeply beyond the limits below.
POOL_DAYS = 7
MAX_PITCHES_YESTERDAY = 20
MAX_PITCHES_3_DAYS = 35


def load_outings(root: Path, year: int) -> pl.DataFrame:
    """One row per pitcher per game, with results against him."""
    plays = clean_plays(read_table(root, year, "plays"))
    results = (
        plate_appearances(plays)
        .drop_nulls("out_woba")
        .group_by(*SIDE, pl.col("out_last_pitcher").alias("pitcher"))
        .agg(pl.col("out_woba").sum().alias("woba_sum"), pl.len().alias("n"))
    )
    return (
        pitching_lines(plays)
        .join(results, on=[*SIDE, "pitcher"], how="left")
        .with_columns(
            pl.col("woba_sum").fill_null(0.0),
            pl.col("n").fill_null(0).cast(pl.Float64),
            (pl.col("order") > 1).alias("relief"),
            pl.lit(year).alias("season"),
        )
    )


def as_players(outings: pl.DataFrame) -> pl.DataFrame:
    return outings.rename({"pitcher": "player", "relief": "role"})


def rate(targets: pl.DataFrame, outings: pl.DataFrame, shrinkage: float = SHRINKAGE,
         decay: float = SEASON_DECAY) -> pl.DataFrame:  # fmt: skip
    """Add a relief rating to rows of pitcher, date and season, from strictly earlier dates."""
    players = targets.rename({"pitcher": "player"}).with_columns(pl.lit(True).alias("role"))
    rated = talent.rate(players, as_players(outings), shrinkage, decay)
    return rated.rename({"player": "pitcher"}).drop("role")


def tune(outings: pl.DataFrame, shrinkages: Sequence[float], decays: Sequence[float]
         ) -> pl.DataFrame:  # fmt: skip
    """Error in predicting relief outings in the tuning years, lowest first."""
    return talent.tune(as_players(outings), True, shrinkages, decays)


def bullpen_pool(outings: pl.DataFrame) -> pl.DataFrame:
    """Relievers each team could draw on before each game, with recent work and rest.

    The pool is everyone whose latest outing was in relief for this team within POOL_DAYS.
    """
    order = pl.col("gid").str.slice(3)  # date then game number, so doubleheaders sort correctly
    games = outings.select(*SIDE, "date", "season").unique().with_columns(order.alias("k"))
    past = outings.select("pitcher", "pitteam", "relief", "pitches", "date", order.alias("k_past"))
    # Match one day back at a time. Matching all dates at once needs far too much memory.
    recent = pl.concat(
        games.join(
            past.with_columns(pl.col("date") + pl.duration(days=gap)), on=["pitteam", "date"]
        ).with_columns(pl.lit(gap, pl.Int64).alias("gap"))
        for gap in range(POOL_DAYS + 1)
    )
    recent = recent.filter(pl.col("k_past") < pl.col("k")).sort("k_past")
    pool = recent.group_by(*SIDE, "date", "season", "pitcher").agg(
        pl.col("gap").min().alias("days_since"),
        pl.col("relief").last().alias("last_was_relief"),
        pl.col("pitches").filter(pl.col("gap") <= 1).sum().alias("pitches_1d"),
        pl.col("pitches").filter(pl.col("gap") <= 3).sum().alias("pitches_3d"),
        ((pl.col("gap") <= 1).any() & (pl.col("gap") == 2).any()).alias("back_to_back"),
    )
    latest_team = outings.select("pitcher", pl.col("date").alias("day"), "pitteam").sort("day")
    return (
        pool.filter("last_was_relief")
        .sort("date")
        .join_asof(latest_team.rename({"pitteam": "latest_team"}), left_on="date", right_on="day",
                   by="pitcher", strategy="backward", allow_exact_matches=False,
                   check_sortedness=False)
        .filter((pl.col("latest_team") == pl.col("pitteam")).fill_null(True))
        .with_columns(
            ((pl.col("pitches_1d") <= MAX_PITCHES_YESTERDAY)
             & (pl.col("pitches_3d") <= MAX_PITCHES_3_DAYS)
             & ~pl.col("back_to_back")).alias("rested"))
        .drop("last_was_relief", "latest_team", "day")
    )  # fmt: skip


def summarise(pool: pl.DataFrame, games: pl.DataFrame) -> pl.DataFrame:
    """One row per team per game: how many arms were rested and how good they were."""
    rested = pl.col("rating").filter(pl.col("rested"))
    totals = pool.group_by(SIDE).agg(
        pl.len().alias("pen_size"),
        pl.col("rested").sum().alias("pen_rested"),
        rested.mean().alias("pen_rating"),
        rested.min().alias("pen_best"),
    )
    return games.join(totals, on=SIDE, how="left").with_columns(
        pl.col("pen_size", "pen_rested").fill_null(0),
        # With nobody known to be rested, such as opening day, assume an average reliever.
        pl.col("pen_rating").is_null().alias("pen_rating_assumed"),
        pl.col("pen_rating").fill_null(pl.col("level")),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rate relievers and find who was rested.")
    parser.add_argument("--first", type=int, default=FIRST_YEAR)
    parser.add_argument("--last", type=int, default=LAST_YEAR)
    parser.add_argument("--tune", action="store_true", help="compare rating settings and stop")
    args = parser.parse_args(argv)
    root = data_dir()
    last = talent.TUNING_YEARS[1] if args.tune else args.last
    outings = pl.concat(load_outings(root, year) for year in range(args.first, last + 1))
    if args.tune:
        print(tune(outings, (100, 200, 300, 400, 600, 900), (0.4, 0.55, 0.7, 0.85, 1.0)))
        return 0
    pool = rate(bullpen_pool(outings), outings)
    level = (
        talent.league_level(as_players(outings)).filter(pl.col("role"))
        .select("date", "level").sort("date")
    )  # fmt: skip
    games = (
        outings.select(*SIDE, "date", "season").unique().sort("date")
        .join_asof(level, on="date", strategy="backward")
    )  # fmt: skip
    summary = summarise(pool, games)
    folder = root / "processed" / "bullpen"
    folder.mkdir(parents=True, exist_ok=True)
    pool.drop("level").write_parquet(folder / "pool.parquet")
    summary.drop("level").write_parquet(folder / "games.parquet")
    print(f"{summary.height:,} team games, {summary['pen_size'].mean():.1f} relievers in the pool, "
          f"{summary['pen_rested'].mean():.1f} rested")  # fmt: skip
    return 0
