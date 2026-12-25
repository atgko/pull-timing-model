"""Check Savant pitch counts against Retrosheet for every pitcher in a season.

The Retrosheet side uses the same season files and the same counting as the decision points, so
this checks the pitch counts the model sees. Savant needs two corrections first: it lists
automatic balls and strikes that nobody threw, and it gives a result to an at-bat cut short by
the last out on the bases, which is not a batter faced.

Games are paired by the surnames of the pitchers who appeared, because Savant's game IDs do not
follow playing order in doubleheaders. Pitchers are then matched by side and order of appearance,
so no shared player ID is needed.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import polars as pl

from pull_timing.config import SEASONS, data_dir
from pull_timing.plays import SIDE, clean_plays, pitching_lines, read_table
from pull_timing.savant import cached_file, days_between

RETROSHEET_TO_SAVANT = {
    "ANA": "LAA", "ARI": "AZ", "CHA": "CWS", "CHN": "CHC", "KCA": "KC", "LAN": "LAD",
    "NYA": "NYY", "NYN": "NYM", "OAK": "ATH", "SDN": "SD", "SFN": "SF", "SLN": "STL", "TBA": "TB",
    "WAS": "WSH",
}  # fmt: skip
AUTOMATIC = ["automatic_ball", "automatic_strike"]
CUT_SHORT = "truncated_pa"
APPEARANCE = ["game", "bottom", "order"]


def with_order(frame: pl.DataFrame, game: str, sort: str) -> pl.DataFrame:
    """Total each pitcher's rows and number pitchers by when they entered.

    A pitcher announced but replaced before doing anything appears in Retrosheet only, so
    pitchers with no pitches and no batters are left out of the numbering.
    """
    return (
        frame.group_by("date", "home", game, "bottom", "pitcher", "name")
        .agg(pl.col("pitches").sum(), pl.col("batters").sum(), pl.col(sort).min().alias("first"))
        .filter(pl.col("pitches") + pl.col("batters") > 0)
        .with_columns(
            pl.col("first").rank("ordinal").over("date", "home", game, "bottom")
            .cast(pl.Int64).alias("order")
        )
    )  # fmt: skip


def retrosheet_counts(root: Path, year: int) -> pl.DataFrame:
    raw = read_table(root, year, "plays")
    bottom = pl.col("top_bot") == "1"
    # Savant calls whoever bats last the home team, even when a series is moved to the other park.
    sides = raw.select(
        *SIDE, bottom.alias("bottom"),
        pl.when(bottom).then("batteam").otherwise("pitteam").replace(RETROSHEET_TO_SAVANT)
        .alias("home"),
    ).unique()  # fmt: skip
    plays = clean_plays(raw).filter(pl.col("gametype") == "regular")
    names = (
        read_table(root, year, "allplayers")
        .unique("id")
        .select(pl.col("id").alias("pitcher"), pl.format("{}, {}", "last", "first").alias("name"))
    )
    lines = (
        pitching_lines(plays)
        .join(sides, on=SIDE)
        .join(names, on="pitcher", how="left")
        .with_columns(pl.col("date").dt.to_string("%Y-%m-%d"), pl.col("gid").alias("game"))
    )
    return with_order(lines, "game", "entered")


def savant_counts(pitches: pl.DataFrame) -> pl.DataFrame:
    result = pl.col("events").drop_nulls().last().over("game_pk", "at_bat_number")
    not_thrown = pl.col("description").is_in(AUTOMATIC)
    final_pitch = pl.col("pitch_number") == pl.col("pitch_number").max().over(
        "game_pk", "at_bat_number"
    )
    counted = pitches.with_columns(
        pl.col("game_date").alias("date"),
        pl.col("home_team").alias("home"),
        (pl.col("inning_topbot") == "Bot").alias("bottom"),
        pl.col("player_name").alias("name"),
        (~not_thrown).cast(pl.Int64).alias("pitches"),
        (final_pitch & (result != CUT_SHORT).fill_null(False)).cast(pl.Int64).alias("batters"),
        (pl.col("at_bat_number") * 100 + pl.col("pitch_number")).alias("position"),
    )
    return with_order(counted, "game_pk", "position")


def surname(name: pl.Expr) -> pl.Expr:
    """Comparable surname from either "Last, First" or "First Last"."""
    last = pl.when(name.str.contains(",")).then(name.str.extract(r"^([^,]+),")).otherwise(
        name.str.extract(r"^\S+\s+(.+)$")
    )  # fmt: skip
    plain = last.str.normalize("NFKD").str.to_lowercase().str.replace_all(r"[^a-z ]", "")
    return plain.str.replace(r" (jr|sr|ii|iii)$", "")


def pair_games(savant: pl.DataFrame, retrosheet: pl.DataFrame) -> pl.DataFrame:
    """The Retrosheet game that shares the most pitchers with each Savant game."""
    keys = ["date", "home", "bottom", "surname"]
    left = savant.with_columns(surname(pl.col("name")).alias("surname"))
    right = retrosheet.with_columns(surname(pl.col("name")).alias("surname"))
    return (
        left.join(right.select(*keys, "game"), on=keys)
        .group_by("game_pk", "game")
        .len()
        .sort("len", "game", descending=[True, False])
        .unique("game_pk", keep="first", maintain_order=True)
        .select("game_pk", "game")
    )


def compare(savant: pl.DataFrame, retrosheet: pl.DataFrame) -> pl.DataFrame:
    """One row per pitching appearance, with a null on the side where it is missing."""
    paired = savant.join(pair_games(savant, retrosheet), on="game_pk", how="left")
    return paired.join(retrosheet, on=APPEARANCE, how="full", coalesce=True, suffix="_retro")


def load_savant(year: int) -> pl.DataFrame:
    season = SEASONS[year]
    files = [cached_file(data_dir(), day, "regular")
             for day in days_between(season.start, season.end)]  # fmt: skip
    columns = ["game_date", "home_team", "game_pk", "inning_topbot", "pitcher", "player_name",
               "at_bat_number", "pitch_number", "events", "description"]  # fmt: skip
    return pl.read_parquet([f for f in files if f], columns=columns).with_columns(
        pl.col("game_pk", "at_bat_number", "pitch_number").cast(pl.Int64)
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("year", type=int, choices=sorted(SEASONS))
    year = parser.parse_args(argv).year
    savant = savant_counts(load_savant(year))
    dates = savant["date"].unique().implode()
    retrosheet = retrosheet_counts(data_dir(), year).filter(pl.col("date").is_in(dates))
    table = compare(savant, retrosheet)
    matched = table.drop_nulls(["pitches", "pitches_retro"])
    gap = (matched["pitches"] - matched["pitches_retro"].cast(pl.Int64)).abs()
    print(f"{year}: {savant['date'].n_unique()} days, {savant['game_pk'].n_unique():,} games in "
          f"Savant, {retrosheet['game'].n_unique():,} in Retrosheet")  # fmt: skip
    print(f"appearances matched: {matched.height:,} of {table.height:,}")
    print(f"same pitch count: {(gap == 0).mean():.2%}, within 1: {(gap <= 1).mean():.2%}, "
          f"largest gap: {gap.max()}")  # fmt: skip
    same_batters = (matched["batters"] == matched["batters_retro"]).mean()
    print(f"same batters faced: {same_batters:.2%}")
    folder = data_dir() / "processed"
    folder.mkdir(parents=True, exist_ok=True)
    table.write_parquet(folder / f"reconcile_{year}.parquet")
    return 0
