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

from pull_timing.config import data_dir
from pull_timing.plays import SIDE, clean_plays, pitching_lines, plate_appearances, read_table
from pull_timing.retrosheet import FIRST_YEAR, LAST_YEAR

# Chosen on 2016 to 2022 by predicting each reliever's next outing. See tune().
SHRINKAGE = 300.0  # plate appearances of average performance mixed into every rating
SEASON_DECAY = 0.55  # weight kept by evidence each time a season passes
LEAGUE_WEIGHT = 5_000.0  # plate appearances of last season's average mixed into this season's
TUNING_YEARS = (2016, 2022)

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


def league_level(outings: pl.DataFrame) -> pl.DataFrame:
    """Average wOBA by role before each date, starting from last season's average."""
    totals = outings.group_by("season", "relief").agg(pl.col("woba_sum", "n").sum())
    last = totals.select(
        (pl.col("season") + 1).alias("season"), "relief",
        (pl.col("woba_sum") / pl.col("n")).alias("last_level"),
    )  # fmt: skip
    own = totals.select("season", "relief", (pl.col("woba_sum") / pl.col("n")).alias("own"))
    daily = (
        outings.group_by("season", "relief", "date")
        .agg(pl.col("woba_sum", "n").sum())
        .sort("date")
        .join(last, on=["season", "relief"], how="left")
        .join(own, on=["season", "relief"])
        # The first season has no earlier one. It only supplies history, so its own average is used.
        .with_columns(pl.coalesce("last_level", "own").alias("start"))
    )
    keys = ["season", "relief"]
    seen_sum = pl.col("woba_sum").cum_sum().over(keys) - pl.col("woba_sum")
    seen_n = pl.col("n").cum_sum().over(keys) - pl.col("n")
    return daily.select(
        *keys, "date",
        ((seen_sum + LEAGUE_WEIGHT * pl.col("start")) / (seen_n + LEAGUE_WEIGHT)).alias("level"),
    )  # fmt: skip


def evidence(outings: pl.DataFrame, decay: float) -> pl.DataFrame:
    """Each pitcher's running evidence after every date: weight and gap from league average.

    Starts and relief outings are each compared with their own role's average, so a starter
    moving to the bullpen brings his record without the starter's harder job counting against
    him.
    """
    first = outings["season"].min()
    fade = decay ** (pl.col("season") - first)  # dividing by this lets one running total do it
    daily = (
        outings.join(league_level(outings), on=["season", "relief", "date"])
        .with_columns((pl.col("woba_sum") - pl.col("n") * pl.col("level")).alias("gap"))
        .group_by("pitcher", "season", "date")
        .agg(pl.col("gap", "n").sum())
        .sort("date")
    )
    return daily.select(
        "pitcher", "date",
        (pl.col("gap") / fade).cum_sum().over("pitcher").alias("gap_total"),
        (pl.col("n") / fade).cum_sum().over("pitcher").alias("n_total"),
    )  # fmt: skip


def rate(targets: pl.DataFrame, outings: pl.DataFrame, shrinkage: float = SHRINKAGE,
         decay: float = SEASON_DECAY) -> pl.DataFrame:  # fmt: skip
    """Add a rating to rows of pitcher, date and season, from strictly earlier dates."""
    first = outings["season"].min()
    fade = decay ** (pl.col("season") - first)
    level = league_level(outings).filter(pl.col("relief")).select("date", "level").sort("date")
    return (
        targets.sort("date")
        .join_asof(evidence(outings, decay).sort("date"), on="date", by="pitcher",
                   strategy="backward", allow_exact_matches=False, check_sortedness=False)
        .join_asof(level, on="date", strategy="backward")
        .with_columns(pl.col("gap_total", "n_total").fill_null(0.0) * fade)
        .with_columns(
            (pl.col("level") + pl.col("gap_total") / (pl.col("n_total") + shrinkage))
            .alias("rating"),
            pl.col("n_total").alias("rating_evidence"),
        )
        .drop("gap_total", "n_total")
    )  # fmt: skip


def tune(outings: pl.DataFrame, shrinkages: Sequence[float], decays: Sequence[float]
         ) -> pl.DataFrame:  # fmt: skip
    """Error in predicting relief outings in the tuning years, lowest first."""
    target = outings.filter(
        pl.col("relief"), pl.col("n") > 0, pl.col("season").is_between(*TUNING_YEARS),
        pl.col("gid").is_not_null(),
    )  # fmt: skip
    rows = []
    for decay in decays:
        for shrinkage in shrinkages:
            rated = rate(target, outings, shrinkage, decay)
            miss = pl.col("woba_sum") / pl.col("n") - pl.col("rating")
            error = rated.select((pl.col("n") * miss**2).sum() / pl.col("n").sum()).item()
            rows.append({"shrinkage": shrinkage, "decay": decay, "error": error})
    return pl.DataFrame(rows).sort("error")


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
    last = TUNING_YEARS[1] if args.tune else args.last
    outings = pl.concat(load_outings(root, year) for year in range(args.first, last + 1))
    if args.tune:
        print(tune(outings, (100, 200, 300, 400, 600, 900), (0.4, 0.55, 0.7, 0.85, 1.0)))
        return 0
    pool = rate(bullpen_pool(outings), outings)
    level = league_level(outings).filter(pl.col("relief")).select("date", "level").sort("date")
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
