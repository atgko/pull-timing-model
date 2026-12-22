"""Download Retrosheet season files, one archive per season.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
import ssl
import sys
import time
import zipfile
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import httpx

from pull_timing.config import data_dir

URL = "https://www.retrosheet.org/downloads/{year}/{year}csvs.zip"
FIRST_YEAR = 2014  # one season before the study, to rate players at the start of 2015
LAST_YEAR = 2026
PAUSE_SECONDS = 5.0
TIMEOUT_SECONDS = 60.0


class RetrosheetError(RuntimeError):
    """The archive could not be downloaded or is damaged."""


def season_file(root: Path, year: int) -> Path | None:
    """The existing archive for a season, whichever date it was pulled on."""
    folder = root / "raw" / "retrosheet"
    return max(folder.glob(f"{year}csvs__pulled-*.zip"), default=None)


def check_archive(path: Path, year: int) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            damaged = archive.testzip()
            names = archive.namelist()
    except zipfile.BadZipFile as error:
        raise RetrosheetError(f"{year}: not a complete zip file") from error
    if damaged or f"{year}plays.csv" not in names:
        raise RetrosheetError(f"{year}: damaged or missing plays, contains {names}")


def pull_season(client: httpx.Client, root: Path, year: int) -> Path:
    """Download one season. A partial or damaged file never counts as finished."""
    folder = root / "raw" / "retrosheet"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{year}csvs__pulled-{date.today().isoformat()}.zip"
    partial = target.with_suffix(".partial")
    try:
        with client.stream("GET", URL.format(year=year)) as response:
            response.raise_for_status()
            with partial.open("wb") as file:
                for chunk in response.iter_bytes():
                    file.write(chunk)
        check_archive(partial, year)
    except httpx.HTTPError as error:
        raise RetrosheetError(f"{year}: download failed, {error!r}") from error
    partial.replace(target)
    return target


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download Retrosheet season files.")
    parser.add_argument("--first", type=int, default=FIRST_YEAR)
    parser.add_argument("--last", type=int, default=LAST_YEAR)
    args = parser.parse_args(argv)
    root = data_dir()
    needed = [y for y in range(args.first, args.last + 1) if not season_file(root, y)]
    context = ssl.create_default_context()
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS, verify=context) as client:
            for position, year in enumerate(needed):
                if position:
                    time.sleep(PAUSE_SECONDS)
                print(f"{year}: {pull_season(client, root, year).name}")
    except RetrosheetError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    print(f"Done: {len(needed)} seasons pulled")
    return 0
