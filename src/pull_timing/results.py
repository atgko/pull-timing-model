"""Compact plate appearance results, one Parquet file per season, for rating players and parks.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

from collections.abc import Iterable
from pathlib import Path

import polars as pl

from pull_timing.plays import SIDE, clean_plays, plate_appearances, read_table


def season_results(root: Path, year: int) -> pl.DataFrame:
    """Every plate appearance that counts toward wOBA, with who, where and which hands.

    Switch hitters are given the side opposite the pitcher. A pitcher at bat is someone who
    batted as the pitcher in most of his plays that season.
    """
    plays = clean_plays(read_table(root, year, "plays"))
    pitchers_at_bat = plays.group_by("batter").agg(
        ((pl.col("bat_f") == "1").mean() > 0.5).alias("pitcher_batting")
    )
    sites = read_table(root, year, "gameinfo").select("gid", "site")
    opposite = pl.when(pl.col("pithand") == "L").then(pl.lit("R")).otherwise(pl.lit("L"))
    return (
        plate_appearances(plays)
        .with_columns(pl.col("pitcher").first().over(SIDE).alias("starter"))
        .drop_nulls("out_kind")
        .join(pitchers_at_bat, on="batter")
        .join(sites, on="gid", how="left")
        .select(
            *SIDE, "batteam", "pa_number", "lp", "date", "gametype", "site", "batter", "pitcher_batting",
            pl.lit(year).alias("season"),
            pl.col("out_last_pitcher").alias("pitcher"),
            (pl.col("out_last_pitcher") != pl.col("starter")).alias("relief"),
            (pl.col("vis_home") == 1).alias("home_batting"),
            pl.col("pithand").alias("throws"),
            pl.when(pl.col("bathand") == "B").then(opposite).otherwise("bathand").alias("side"),
            pl.col("out_kind").alias("kind"),
            pl.col("out_woba").alias("woba"),
        )
    )  # fmt: skip


def load_results(root: Path, years: Iterable[int]) -> pl.DataFrame:
    """Results for the given seasons, building any season that is not stored yet."""
    folder = root / "processed" / "results"
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    for year in years:
        file = folder / f"{year}.parquet"
        if not file.exists():
            partial = file.with_suffix(".partial")
            season_results(root, year).write_parquet(partial)
            partial.replace(file)
        frames.append(pl.read_parquet(file))
    return pl.concat(frames)
