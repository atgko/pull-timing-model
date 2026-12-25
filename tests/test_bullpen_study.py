"""Tests on made-up outings."""

from datetime import date

import polars as pl

from pull_timing import bullpen_study as study


def outings(*rows):
    """Rows of pitcher, season, day in April, and whether it was relief."""
    return pl.DataFrame([
        {"gid": f"G{season}{day}", "pitcher": who, "season": season,
         "date": date(season, 4, day), "relief": relief}
        for who, season, day, relief in rows
    ])  # fmt: skip


def role(rows, who, season, day):
    found = study.starter_roles(outings(*rows)).filter(
        pl.col("pitcher") == who, pl.col("date") == date(season, 4, day))  # fmt: skip
    return found["starter_role"].item()


def test_role_uses_earlier_dates_only():
    rows = [("a", 2025, 1, False), ("a", 2025, 6, True), ("a", 2025, 9, True), ("a", 2025, 12, True)]
    assert role(rows, "a", 2025, 6) is True
    assert role(rows, "a", 2025, 9) is False  # one start and one relief outing is not a starter


def test_first_outing_uses_last_season():
    rows = [("a", 2024, 1, False), ("a", 2024, 6, False), ("a", 2025, 1, True)]
    assert role(rows, "a", 2025, 1) is True


def test_unknown_pitcher_is_a_reliever():
    assert role([("new", 2025, 1, True)], "new", 2025, 1) is False


def test_bands_include_their_lower_edge():
    bands = pl.DataFrame({"leverage": [0.0, 0.84, 0.85, 1.49, 1.5, 4.0]}).select(study.band())
    assert bands["band"].to_list() == ["low", "low", "medium", "medium", "high", "high"]


def test_position_players_found_but_two_way_starters_kept():
    def batter(pitcher, hitter, relief):
        return {"season": 2025, "pitcher": pitcher, "batter": hitter, "relief": relief}

    rows = pl.DataFrame(
        [batter("catcher", "x", True)] + [batter("arm", "catcher", True)] * 3
        + [batter("star", "x", False)] + [batter("arm", "star", True)] * 3
    )  # fmt: skip
    assert study.position_players(rows)["pitcher"].to_list() == ["catcher"]
