"""Turn Retrosheet play rows into one row per plate appearance.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import io
import zipfile
from pathlib import Path

import polars as pl

from pull_timing.retrosheet import ejections_file, season_file

SIDE = ["gid", "pitteam"]
LINEUP = [f"l{slot}" for slot in range(1, 10)]
TEXT = ["gid", "date", "gametype", "batteam", "pitteam", "batter", "bat_f", "pitcher", "event",
        "br1_pre", "br2_pre", "br3_pre", "bathand", "pithand", *LINEUP]  # fmt: skip
NUMBERS = ["pn", "inning", "vis_home", "lp", "nump", "pa", "outs_pre", "outs_post", "score_v",
           "score_h", "runs", "single", "double", "triple", "hr", "walk", "iw", "hbp", "sh",
           "xi", "k"]  # fmt: skip
PLAY_COLUMNS = [*TEXT, *NUMBERS, "top_bot"]  # the other 140 or so are never used
KINDS = ["out", "strikeout", "walk", "hbp", "single", "double", "triple", "hr"]
# 2019 weights for every season, as in Brill, Deshpande and Wyner.
WOBA = {"unintentional_walk": 0.69, "hbp": 0.719, "single": 0.87, "double": 1.217,
        "triple": 1.529, "hr": 1.94}  # fmt: skip


def read_table(root: Path, year: int, name: str) -> pl.DataFrame:
    archive = season_file(root, year)
    if archive is None:
        raise FileNotFoundError(f"no Retrosheet archive for {year}")
    columns = PLAY_COLUMNS if name == "plays" else None
    with zipfile.ZipFile(archive) as file:
        content = io.BytesIO(file.read(f"{year}{name}.csv"))
    return pl.read_csv(content, infer_schema=False, columns=columns)


def read_ejections(root: Path) -> pl.DataFrame:
    """Every ejection: game, person and inning. The inning is -1 when it is not known."""
    archive = ejections_file(root)
    if archive is None:
        raise FileNotFoundError("no Retrosheet ejections file")
    with zipfile.ZipFile(archive) as file:
        content = io.BytesIO(file.read("ejections.csv"))
    return pl.read_csv(content, infer_schema=False, encoding="utf8-lossy").select(
        pl.col("GAMEID").alias("gid"),
        pl.col("EJECTEE").alias("person"),
        pl.col("INNING").cast(pl.Int64, strict=False).fill_null(-1).alias("ejected_in"),
    )


def clean_plays(raw: pl.DataFrame) -> pl.DataFrame:
    """Type the columns, leave out the All-Star game and number plate appearances.

    A new plate appearance starts when the row before it finished one, or when the inning
    changes. Rows that only announce a substitution and carry no pitches are dropped, and so are
    repeated rows (Retrosheet lists one 2019 game twice). A suspended game keeps the date it
    started, so it stays one game.
    """
    unfinished_before = pl.col("pa").shift(1).over(SIDE) == 0
    same_inning = pl.col("inning") == pl.col("inning").shift(1).over(SIDE)
    starts_new = ~(unfinished_before & same_inning).fill_null(False)
    return (
        raw.select(*TEXT, pl.col(NUMBERS).cast(pl.Int64))
        .filter(pl.col("gametype") != "allstar")
        .unique(["gid", "pn"], keep="first")
        .filter(~((pl.col("event") == "NP") & (pl.col("nump").fill_null(0) == 0)))
        .with_columns(pl.col("date").str.to_date("%Y%m%d"), pl.col("nump").fill_null(0))
        .sort("gid", "pn")
        .with_columns(
            pl.col("date").first().over("gid"),
            (pl.col("date") != pl.col("date").first().over("gid")).alias("resumed"),
        )
        .with_columns(starts_new.cast(pl.Int64).cum_sum().over(SIDE).alias("pa_number"))
    )


def plate_appearances(plays: pl.DataFrame) -> pl.DataFrame:
    """State when each plate appearance began, and what came of it (columns named out_)."""
    scored = plays.with_columns(
        (pl.col("walk") - pl.col("iw")).alias("unintentional_walk"),
        (pl.col("single") + pl.col("double") + pl.col("triple") + pl.col("hr")).alias("hit"),
        (pl.col("walk") + pl.col("hbp")).alias("free_pass"),
    ).with_columns(
        pl.sum_horizontal(pl.col(name) * weight for name, weight in WOBA.items()).alias("woba"),
        ((pl.col("pa") == 1) & (pl.col("iw") + pl.col("sh") + pl.col("xi") == 0)).alias("counts"),
    )
    at_start = ["date", "gametype", "batteam", "inning", "vis_home", "lp", "batter", "pitcher",
                "outs_pre", "score_v", "score_h", "resumed", "bathand", "pithand",
                *LINEUP]  # fmt: skip
    kind = pl.coalesce(
        *[pl.when(pl.col(column).max() == 1).then(pl.lit(name)) for name, column in
          (("hr", "hr"), ("triple", "triple"), ("double", "double"), ("single", "single"),
           ("hbp", "hbp"), ("walk", "walk"), ("strikeout", "k"))],
        pl.lit("out"),
    )  # fmt: skip
    return (
        scored.group_by(*SIDE, "pa_number", maintain_order=True)
        .agg(
            pl.col(at_start).first(),
            *[pl.col(f"br{base}_pre").first().is_not_null().alias(f"on_{base}")
              for base in (1, 2, 3)],
            pl.col("pitcher").last().alias("out_last_pitcher"),
            (pl.col("pa").max() == 1).alias("out_finished"),
            pl.when(pl.col("counts").any()).then(pl.col("woba").sum()).alias("out_woba"),
            pl.when(pl.col("counts").any()).then(kind).alias("out_kind"),
            pl.col("hit").sum().alias("out_hits"),
            pl.col("free_pass").sum().alias("out_free_passes"),
            pl.col("runs").sum().alias("out_runs"),
            pl.col("nump").sum().alias("out_pitches"),
            (pl.col("outs_post").last() - pl.col("outs_pre").first()).alias("out_outs"),
        )
        .sort(*SIDE, "pa_number")
    )  # fmt: skip


def pitching_lines(plays: pl.DataFrame) -> pl.DataFrame:
    """One row per pitcher per game: order of entry, pitches and batters faced."""
    return (
        plays.group_by("gid", "date", "pitteam", "pitcher")
        .agg(
            pl.col("pn").min().alias("entered"),
            pl.col("nump").sum().alias("pitches"),
            pl.col("pa").sum().alias("batters"),
        )
        .with_columns(pl.col("entered").rank("ordinal").over(SIDE).cast(pl.Int64).alias("order"))
        .sort("date", "gid", "pitteam", "order")
    )
