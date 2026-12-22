"""Command line entry point for the Savant pull."""

import argparse
import ssl
import sys
from collections.abc import Sequence
from datetime import date

import httpx

from pull_timing import savant
from pull_timing.config import SEASONS, data_dir

MIN_DELAY_SECONDS = 3.0
GAME_COUNT_TOLERANCE = 5


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pull and cache Savant pitch data by day.")
    commands = parser.add_subparsers(dest="command", required=True)

    season = commands.add_parser("season", help="pull one regular season")
    season.add_argument("year", type=int, choices=sorted(SEASONS))

    days = commands.add_parser("days", help="pull a date range")
    days.add_argument("start", type=date.fromisoformat)
    days.add_argument("end", type=date.fromisoformat)
    days.add_argument("--kind", choices=sorted(savant.GAME_TYPES), default="regular")

    for command in (season, days):
        command.add_argument("--delay", type=float, default=5.0, help="seconds between requests")

    commands.add_parser("status", help="compare cached games with the schedule")
    return parser


def print_status() -> None:
    for year, season in SEASONS.items():
        games, missing_days = savant.count_games(data_dir(), season.start, season.end)
        if missing_days:
            note = f"{missing_days} days not pulled"
        elif abs(games - season.scheduled_games) > GAME_COUNT_TOLERANCE:
            note = "CHECK: game count is off"
        else:
            note = "complete"
        print(f"{year}: {games} of {season.scheduled_games} scheduled games, {note}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "status":
        print_status()
        return 0
    if args.delay < MIN_DELAY_SECONDS:
        parser.error(f"--delay must be at least {MIN_DELAY_SECONDS:g} seconds")

    if args.command == "season":
        season = SEASONS[args.year]
        start, end, kind = season.start, season.end, "regular"
    else:
        start, end, kind = args.start, args.end, args.kind
    if start > end:
        parser.error("start must not be after end")

    try:
        # The default context trusts the Windows certificate store, which antivirus software
        # that inspects HTTPS relies on.
        with httpx.Client(
            timeout=savant.TIMEOUT_SECONDS,
            follow_redirects=True,
            verify=ssl.create_default_context(),
        ) as client:
            summary = savant.pull_days(client, data_dir(), start, end, kind, args.delay)
    except (savant.SavantError, ValueError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    print(
        f"Done: {summary.downloaded} days pulled, {summary.cached} already cached, "
        f"{summary.rows} pitches"
    )
    return 0
