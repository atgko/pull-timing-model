"""Paths and season dates."""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DATA_DIR_ENV = "PULL_TIMING_DATA"
DEFAULT_DATA_DIR = Path("C:/data/pull-timing")


@dataclass(frozen=True)
class Season:
    """Regular-season window and scheduled game count, used as a completeness check."""

    start: date
    end: date
    scheduled_games: int = 2430


SEASONS = {
    2015: Season(date(2015, 4, 5), date(2015, 10, 4)),
    2016: Season(date(2016, 4, 3), date(2016, 10, 2)),
    2017: Season(date(2017, 4, 2), date(2017, 10, 1)),
    2018: Season(date(2018, 3, 29), date(2018, 10, 1)),
    2019: Season(date(2019, 3, 20), date(2019, 9, 30)),
    2020: Season(date(2020, 7, 23), date(2020, 9, 28), scheduled_games=900),
    2021: Season(date(2021, 4, 1), date(2021, 10, 3)),
    2022: Season(date(2022, 4, 7), date(2022, 10, 5)),
    2023: Season(date(2023, 3, 30), date(2023, 10, 2)),
    2024: Season(date(2024, 3, 20), date(2024, 9, 30)),
    2025: Season(date(2025, 3, 18), date(2025, 9, 28)),
    2026: Season(date(2026, 3, 25), date(2026, 9, 28)),
}


def data_dir() -> Path:
    """Data folder. Kept outside OneDrive so cached files are never synced."""
    return Path(os.environ.get(DATA_DIR_ENV) or DEFAULT_DATA_DIR)
