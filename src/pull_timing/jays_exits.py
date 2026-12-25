"""Blue Jays starts checked by hand for exits the manager did not choose.

Sources and reasoning are in docs/jays-exits.md. Use this for the Blue Jays' own story only.
No other team has been checked this way, so a league comparison must rely on the automatic flags,
or the Blue Jays would be the only team with their injuries taken out.
"""

from datetime import date

import polars as pl

TEAM = "TOR"
LEFT_OUT = {
    (date(2025, 3, 29), "schem001"): "lat",
    (date(2025, 4, 27), "gausk001"): "ejected",
    (date(2026, 3, 30), "poncc002"): "knee",
    (date(2026, 4, 5), "lauee001"): "illness",
    (date(2026, 4, 6), "schem001"): "forearm",
    (date(2026, 5, 24), "ceasd001"): "hamstring",
    (date(2026, 8, 10), "tailj001"): "forearm",
}
# On the injured list soon after, but the exit itself looks like a choice. Show both ways.
CLOSE_CALLS = [
    (date(2025, 6, 14), "franb002"),
    (date(2026, 4, 24), "schem001"),
    (date(2026, 6, 10), "schem001"),
    (date(2026, 8, 20), "biebs001"),
]


def mark_exits(starts: pl.DataFrame) -> pl.DataFrame:
    """Add checked_exit: "left out", "close call" or null. Needs pitteam, date and starter.

    The starter is matched as well as the date, because of doubleheaders.
    """
    verdicts = dict.fromkeys(LEFT_OUT, "left out") | dict.fromkeys(CLOSE_CALLS, "close call")
    checked = pl.DataFrame(
        [(TEAM, day, starter, verdict) for (day, starter), verdict in verdicts.items()],
        schema=["pitteam", "date", "starter", "checked_exit"], orient="row",
    )  # fmt: skip
    return starts.join(checked, on=["pitteam", "date", "starter"], how="left",
                       maintain_order="left")  # fmt: skip
