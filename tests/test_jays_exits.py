from datetime import date

import polars as pl

from pull_timing import jays_exits


def test_only_checked_blue_jays_starts_are_marked():
    starts = pl.DataFrame({
        "pitteam": ["TOR", "TOR", "TOR", "BOS"],
        "date": [date(2025, 4, 27), date(2026, 8, 20), date(2025, 4, 27), date(2025, 4, 27)],
        "starter": ["gausk001", "biebs001", "bassc001", "gausk001"],
    })  # fmt: skip
    marked = jays_exits.mark_exits(starts)["checked_exit"].to_list()
    assert marked == ["left out", "close call", None, None]


def test_no_start_is_on_both_lists():
    assert not set(jays_exits.LEFT_OUT) & set(jays_exits.CLOSE_CALLS)
