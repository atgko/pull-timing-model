"""Check Savant pitch counts against Retrosheet for every pitcher in a season.

Both sources need a correction first:
- Retrosheet repeats a plate appearance's pitches when something happens partway through it,
  such as a stolen base, so adding up the rows counts those pitches twice.
- Savant lists automatic balls and strikes, such as the four in an intentional walk since 2017,
  that nobody threw.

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
from pull_timing.reproduce import CSV
from pull_timing.savant import cached_file, days_between

RETROSHEET_TO_SAVANT = {
    "ANA": "LAA", "ARI": "AZ", "CHA": "CWS", "CHN": "CHC", "KCA": "KC", "LAN": "LAD",
    "NYA": "NYY", "NYN": "NYM", "OAK": "ATH", "SDN": "SD", "SFN": "SF", "SLN": "STL", "TBA": "TB",
    "WAS": "WSH",
}  # fmt: skip
NOT_THROWN = "[^A-Z]|[ANV]"  # pickoffs and notes, then automatic strikes, no pitch, automatic balls
AUTOMATIC = ["automatic_ball", "automatic_strike"]
APPEARANCE = ["game", "bottom", "order"]


def with_order(frame: pl.DataFrame, game: str, sort: str) -> pl.DataFrame:
    """Total each pitcher's rows and number pitchers by when they entered."""
    return (
        frame.group_by("date", "home", game, "bottom", "pitcher", "name")
        .agg(pl.col("pitches").sum(), pl.col("batters").sum(), pl.col(sort).min().alias("first"))
        .with_columns(
            pl.col("first").rank("ordinal").over("date", "home", game, "bottom").alias("order")
        )
    )


def retrosheet_counts(source: Path, year: int) -> pl.DataFrame:
    rows = (
        pl.scan_csv(source, infer_schema=False, null_values=["NA"])
        .filter(pl.col("YEAR") == str(year))
        .select(
            pl.col("row_idx").cast(pl.Int64),
            pl.col("GAME_ID").alias("game"),
            pl.col("DATE").alias("date"),
            pl.col("GAME_ID").str.slice(0, 3).replace(RETROSHEET_TO_SAVANT).alias("home"),
            pl.col("INNING").alias("inning"),
            (pl.col("BAT_HOME_IND") == "1").alias("bottom"),
            pl.col("PIT_ID").alias("pitcher"),
            pl.col("PIT_NAME").alias("name"),
            (pl.col("PA_IND") == "TRUE").alias("finished"),
            pl.col("PITCH_SEQ_TX").fill_null("").str.replace_all(NOT_THROWN, "").alias("sequence"),
        )
        .collect()
        .sort("row_idx")
    )
    following = pl.col("sequence").shift(-1).over("game", "inning", "bottom")
    repeated = ~pl.col("finished") & following.str.starts_with(pl.col("sequence")).fill_null(False)
    counted = rows.with_columns(
        pl.when(repeated).then(0).otherwise(pl.col("sequence").str.len_chars()).alias("pitches"),
        pl.col("finished").cast(pl.Int64).alias("batters"),
    )
    return with_order(counted, "game", "row_idx")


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
        (final_pitch & (result.is_not_null())).cast(pl.Int64).alias("batters"),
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
    parser.add_argument("year", type=int, choices=range(2015, 2020))
    year = parser.parse_args(argv).year
    savant = savant_counts(load_savant(year))
    dates = savant["date"].unique().implode()
    retrosheet = retrosheet_counts(data_dir() / CSV, year).filter(pl.col("date").is_in(dates))
    table = compare(savant, retrosheet)
    matched = table.drop_nulls(["pitches", "pitches_retro"])
    gap = (matched["pitches"] - matched["pitches_retro"].cast(pl.Int64)).abs()
    print(f"{year}: {savant['date'].n_unique()} days with games")
    print(f"appearances matched: {matched.height:,} of {table.height:,}")
    print(f"same pitch count: {(gap == 0).mean():.2%}, within 1: {(gap <= 1).mean():.2%}, "
          f"largest gap: {gap.max()}")  # fmt: skip
    same_batters = (matched["batters"] == matched["batters_retro"]).mean()
    print(f"same batters faced: {same_batters:.2%}")
    folder = data_dir() / "processed"
    folder.mkdir(parents=True, exist_ok=True)
    table.write_parquet(folder / f"reconcile_{year}.parquet")
    return 0
