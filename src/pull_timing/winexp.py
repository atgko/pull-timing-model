"""Win expectancy and leverage index, built only from Retrosheet plays.

How often each base-out state turns into each other one, and with how many runs, is counted from
innings 1 to 8. Playing those chances forward gives the home team's chance of winning from any
inning, score, outs and runners, for two equal teams. Leverage is how much the next batter usually
moves that chance, divided by the average for all regular-season batters, so 1.0 is average.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing.plays import LINEUP, SIDE, clean_plays, plate_appearances, read_table

Array = np.ndarray
TABLE_YEARS = range(2015, 2025)  # stops before the Blue Jays seasons being studied
STATES = 24  # 8 sets of runners for each number of outs
OVER = STATES  # the half-inning has ended
MAX_RUNS = 8  # most runs counted on one batter
MAX_LEAD = 15
LEADS = np.arange(-MAX_LEAD, MAX_LEAD + 1)
REGULATION = 9
RUNNER_ON_SECOND = 2  # state with nobody out and a runner on second
SETTLED = 1e-10
MAX_ROUNDS = 2_000
STATE_COLUMNS = ["inning", "scheduled", "vis_home", "state", "home_lead", "ghost"]


@dataclass(frozen=True)
class Table:
    """home[ghost, inning, half, state, lead]: the home team's chance of winning.

    Innings are 0 to 8 for regulation and 9 for every extra inning. Half 0 is the top. ghost is 1
    when extra innings start with a runner on second. swing has the same shape and holds the
    average size of the change the next batter makes. average_swing is the mean over real batters.
    """

    home: Array
    swing: Array
    average_swing: float


def add_state(appearances: pl.DataFrame, games: pl.DataFrame) -> pl.DataFrame:
    """Add base-out state, home lead, scheduled innings and the extra-inning rule.

    A few rows were recorded after the third out. They hold no result and are dropped.
    """
    runners = sum(pl.col(f"on_{base}").cast(pl.Int64) * 2 ** (base - 1) for base in (1, 2, 3))
    rules = games.select(
        "gid", "site", "hometeam", "wteam",
        pl.col("innings").cast(pl.Int64, strict=False).fill_null(REGULATION).alias("scheduled"),
        (pl.col("tiebreaker") == "2").fill_null(False).cast(pl.Int64).alias("ghost"),
    ).unique("gid")  # fmt: skip
    return appearances.filter(pl.col("outs_pre") < 3).join(rules, on="gid", how="left").with_columns(
        (pl.col("outs_pre") * 8 + runners).alias("state"),
        (pl.col("score_h") - pl.col("score_v")).alias("home_lead"),
    )


def load_state(root: Path, year: int) -> pl.DataFrame:
    """Every plate appearance of a season with its state, stored after the first build."""
    file = root / "processed" / "leverage" / f"{year}.parquet"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        plays = clean_plays(read_table(root, year, "plays"))
        frame = add_state(plate_appearances(plays), read_table(root, year, "gameinfo"))
        partial = file.with_suffix(".partial")
        frame.drop(LINEUP).write_parquet(partial)
        partial.replace(file)
    return pl.read_parquet(file)


def transitions(appearances: pl.DataFrame) -> Array:
    """chance[state, next state, runs] for one batter, from complete innings 1 to 8.

    The 9th and later are left out because a winning run ends the inning early.
    """
    half = [*SIDE, "inning"]
    outs_after = (pl.col("outs_pre") + pl.col("out_outs")).last().over(half)
    rows = (
        appearances.filter(pl.col("inning") < REGULATION, pl.col("inning") < pl.col("scheduled"))
        .sort(*SIDE, "pa_number")
        .filter(outs_after == 3)
        .with_columns(pl.col("state").shift(-1).over(half).fill_null(OVER).alias("then"))
        .group_by("state", "then", pl.col("out_runs").clip(0, MAX_RUNS).alias("runs"))
        .len()
    )
    counts = np.zeros((STATES, STATES + 1, MAX_RUNS + 1))
    counts[rows["state"], rows["then"], rows["runs"]] = rows["len"]
    return counts / counts.sum(axis=(1, 2), keepdims=True)


def shifted(values: Array, runs: int) -> Array:
    """Values at the lead after runs score (positive for the home team), along the last axis."""
    columns = np.clip(np.arange(len(LEADS)) + runs, 0, len(LEADS) - 1)
    return values[..., columns]


def play_half(chance: Array, after: Array, sign: int, walk_off: bool) -> Array:
    """Home win chance by state and lead in one half-inning, given the chance once it ends."""
    values = np.tile(after, (STATES + 1, 1))
    for _ in range(MAX_ROUNDS):
        if walk_off:
            values[:, LEADS > 0] = 1.0
        new = sum(chance[:, :, runs] @ shifted(values, sign * runs) for runs in range(MAX_RUNS + 1))
        change = np.abs(new - values[:STATES]).max()
        values = np.vstack([new, after])
        if change < SETTLED:
            break
    else:
        raise RuntimeError("win expectancy did not settle")
    if walk_off:
        values[:, LEADS > 0] = 1.0
    return values[:STATES]


def play_inning(chance: Array, later: Array, last: bool) -> Array:
    """Both halves of an inning. later is the home chance if the game goes on after it."""
    won = (LEADS > 0).astype(float)
    bottom_end = np.where(LEADS == 0, later, won) if last else later
    bottom = play_half(chance, bottom_end, 1, walk_off=last)
    top_end = np.where(LEADS > 0, 1.0, bottom[0]) if last else bottom[0]
    return np.stack([play_half(chance, top_end, -1, walk_off=False), bottom])


def extra_inning(chance: Array, start: int) -> Array:
    """An extra inning that starts in the given state and repeats until someone wins."""
    tied = 0.5
    for _ in range(MAX_ROUNDS):
        won = (LEADS > 0).astype(float)
        bottom = play_half(chance, np.where(LEADS == 0, tied, won), 1, walk_off=True)
        top_end = np.where(LEADS > 0, 1.0, bottom[start])
        top = play_half(chance, top_end, -1, walk_off=False)
        now = float(top[start, MAX_LEAD])
        if abs(now - tied) < SETTLED:
            return np.stack([top, bottom])
        tied = now
    raise RuntimeError("extra innings did not settle")


def win_table(chance: Array) -> Array:
    """home[ghost, inning, half, state, lead]. See Table."""
    tables = []
    for start in (0, RUNNER_ON_SECOND):
        extra = extra_inning(chance, start)
        innings = [extra]
        later = np.where(LEADS == 0, extra[0, start], (LEADS > 0).astype(float))
        for number in range(REGULATION, 0, -1):
            innings.insert(0, play_inning(chance, later, last=number == REGULATION))
            later = innings[0][0, 0]
        tables.append(np.stack(innings))
    return np.stack(tables)


def swings(chance: Array, home: Array) -> Array:
    """Average absolute change in win chance made by the next batter."""
    result = np.zeros_like(home)
    ghosts, innings = home.shape[:2]
    for ghost in range(ghosts):
        start = RUNNER_ON_SECOND if ghost else 0
        for inning in range(innings):
            last = inning >= REGULATION - 1
            following = home[ghost, min(inning + 1, innings - 1), 0, start if last else 0]
            won = (LEADS > 0).astype(float)
            ends = (
                np.where(LEADS > 0, 1.0, home[ghost, inning, 1, start if inning == REGULATION
                                              else 0]) if last
                else home[ghost, inning, 1, 0],
                np.where(LEADS == 0, following, won) if last else following,
            )  # fmt: skip
            for half, sign in ((0, -1), (1, 1)):
                now = home[ghost, inning, half]
                values = np.vstack([now, ends[half]])
                for runs in range(MAX_RUNS + 1):
                    after = shifted(values, sign * runs)
                    gap = np.abs(after[None, :, :] - now[:, None, :])
                    result[ghost, inning, half] += (chance[:, :, runs, None] * gap).sum(axis=1)
    return result


def position(rows: pl.DataFrame) -> tuple[Array, ...]:
    """Where each plate appearance sits in the table. Short games are lined up by their end."""
    inning = pl.col("inning") + REGULATION - pl.col("scheduled")
    where = rows.select(
        "ghost",
        (inning - 1).clip(0, REGULATION).alias("inning"),
        "vis_home",
        "state",
        (pl.col("home_lead").clip(-MAX_LEAD, MAX_LEAD) + MAX_LEAD).alias("lead"),
    )
    return tuple(where[name].to_numpy() for name in where.columns)


def build(appearances: pl.DataFrame) -> Table:
    """The table from regular-season plate appearances."""
    chance = transitions(appearances)
    home = win_table(chance)
    swing = swings(chance, home)
    return Table(home, swing, float(swing[position(appearances)].mean()))


def add_leverage(rows: pl.DataFrame, table: Table) -> pl.DataFrame:
    """Add home_win (before the plate appearance) and leverage to rows with STATE_COLUMNS."""
    where = position(rows)
    return rows.with_columns(
        pl.Series("home_win", table.home[where]),
        pl.Series("leverage", table.swing[where] / table.average_swing),
    )


def load_table(root: Path) -> Table:
    """The table used by the study, from regular seasons 2015 to 2024."""
    file = root / "processed" / "leverage" / "table.npz"
    if not file.exists():
        columns = [*SIDE, "pa_number", "gametype", "out_outs", "out_runs", "outs_pre",
                   *STATE_COLUMNS]  # fmt: skip
        table = build(pl.concat(
            load_state(root, year).select(columns).filter(pl.col("gametype") == "regular")
            for year in TABLE_YEARS
        ))  # fmt: skip
        np.savez(file, home=table.home, swing=table.swing, average_swing=table.average_swing)
    stored = np.load(file)
    return Table(stored["home"], stored["swing"], float(stored["average_swing"]))
