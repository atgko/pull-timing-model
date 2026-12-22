"""Download and cache Baseball Savant pitch data, one day per request.

Every column is stored as text. Types are assigned in the processing step, so an
all-empty column on one day cannot give that day's file a different schema.
"""

import io
import random
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import httpx
import polars as pl

CSV_URL = "https://baseballsavant.mlb.com/statcast_search/csv"
ROW_CAP = 25_000
MAX_ATTEMPTS = 4
BACKOFF_SECONDS = 10.0
TIMEOUT_SECONDS = 90.0
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
GAME_TYPES = {"regular": ("R",), "postseason": ("F", "D", "L", "W")}

REQUIRED_COLUMNS = frozenset(
    [
        "game_pk",
        "game_date",
        "game_type",
        "inning",
        "inning_topbot",
        "outs_when_up",
        "balls",
        "strikes",
        "on_1b",
        "on_2b",
        "on_3b",
        "home_team",
        "away_team",
        "home_score",
        "away_score",
        "pitcher",
        "batter",
        "stand",
        "p_throws",
        "at_bat_number",
        "pitch_number",
        "release_speed",
        "release_pos_x",
        "release_pos_z",
        "release_extension",
        "release_spin_rate",
        "pfx_x",
        "pfx_z",
        "pitch_type",
        "plate_x",
        "plate_z",
        "n_thruorder_pitcher",
        "pitcher_days_since_prev_game",
        "events",
        "description",
        "woba_value",
        "woba_denom",
        "estimated_woba_using_speedangle",
        "launch_speed",
        "launch_angle",
        "delta_run_exp",
    ]
)


class SavantError(RuntimeError):
    """Savant returned something that must not be cached."""


@dataclass(frozen=True)
class PullSummary:
    downloaded: int
    cached: int
    rows: int


def days_between(start: date, end: date) -> Iterator[date]:
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def request_params(day: date, kind: str) -> dict[str, str]:
    return {
        "all": "true",
        "type": "details",
        "player_type": "pitcher",
        "hfGT": "".join(f"{code}|" for code in GAME_TYPES[kind]),
        "game_date_gt": day.isoformat(),
        "game_date_lt": day.isoformat(),
    }


def cached_file(root: Path, day: date, kind: str) -> Path | None:
    """The existing file for a day, whichever date it was pulled on."""
    folder = root / "raw" / "savant" / kind / str(day.year)
    return max(folder.glob(f"{day.isoformat()}__pulled-*.parquet"), default=None)


def parse_day(content: bytes, day: date, kind: str) -> pl.DataFrame:
    """Parse one day's CSV, rejecting anything incomplete or unexpected."""
    try:
        frame = pl.read_csv(io.BytesIO(content), infer_schema=False)
    except pl.exceptions.PolarsError as error:
        raise SavantError(f"{day}: response is not a readable CSV: {error}") from error

    missing = REQUIRED_COLUMNS - set(frame.columns)
    if missing:
        raise SavantError(f"{day}: missing columns {sorted(missing)}; starts {content[:120]!r}")
    if frame.height >= ROW_CAP:
        raise SavantError(f"{day}: {frame.height} rows reaches the cap, so data may be cut off")

    wrong_dates = set(frame["game_date"].unique()) - {day.isoformat()}
    if wrong_dates:
        raise SavantError(f"{day}: contains other dates {wrong_dates}")
    wrong_types = set(frame["game_type"].unique()) - set(GAME_TYPES[kind])
    if wrong_types:
        raise SavantError(f"{day}: contains other game types {wrong_types}")
    if frame.select("game_pk", "at_bat_number", "pitch_number").is_duplicated().any():
        raise SavantError(f"{day}: contains duplicate pitches")
    return frame


def fetch_day(
    client: httpx.Client, day: date, kind: str, sleep: Callable[[float], None] = time.sleep
) -> bytes:
    """Fetch one day, retrying temporary failures. A refusal such as 403 stops the run."""
    problem = ""
    for attempt in range(MAX_ATTEMPTS):
        if attempt:
            sleep(BACKOFF_SECONDS * 2 ** (attempt - 1))
        try:
            response = client.get(CSV_URL, params=request_params(day, kind))
        except httpx.TransportError as error:
            problem = repr(error)
            continue
        if response.status_code == httpx.codes.OK:
            return response.content
        problem = f"HTTP {response.status_code}"
        if response.status_code not in RETRY_STATUSES:
            break
    raise SavantError(f"{day}: download failed, {problem}")


def save_day(frame: pl.DataFrame, root: Path, day: date, kind: str, pulled: date) -> Path:
    """Write through a temporary file, so an interrupted run never leaves a partial cache."""
    folder = root / "raw" / "savant" / kind / str(day.year)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{day.isoformat()}__pulled-{pulled.isoformat()}.parquet"
    partial = target.with_suffix(".partial")
    frame.write_parquet(partial, compression="zstd")
    partial.replace(target)
    return target


def pull_days(
    client: httpx.Client,
    root: Path,
    start: date,
    end: date,
    kind: str = "regular",
    delay: float = 5.0,
    sleep: Callable[[float], None] = time.sleep,
    report: Callable[[str], None] = print,
) -> PullSummary:
    """Pull each uncached day in order, one request at a time, pausing between requests."""
    today = date.today()
    if end >= today:
        raise ValueError("end must be before today, or an unfinished day would be cached")
    downloaded = cached = rows = 0
    for day in days_between(start, end):
        if cached_file(root, day, kind):
            cached += 1
            continue
        if downloaded:
            sleep(delay + random.uniform(0, delay / 2))
        frame = parse_day(fetch_day(client, day, kind, sleep), day, kind)
        save_day(frame, root, day, kind, pulled=today)
        downloaded += 1
        rows += frame.height
        report(f"{day}: {frame.height} pitches, {frame['game_pk'].n_unique()} games")
    return PullSummary(downloaded, cached, rows)


def count_games(root: Path, start: date, end: date, kind: str = "regular") -> tuple[int, int]:
    """Return (distinct games cached, days not cached yet)."""
    files = [cached_file(root, day, kind) for day in days_between(start, end)]
    games: set[str] = set()
    for file in filter(None, files):
        games |= set(pl.read_parquet(file, columns=["game_pk"])["game_pk"])
    return len(games), files.count(None)
