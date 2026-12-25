"""Rebuild the leverage study: every table, then the three charts (needs Chrome).

Tables are copied to docs/leverage-study/tables, so each published number can be traced.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path

import polars as pl
from league_chart import BLUE, GRID, INK, SOFT, SURFACE, WIDTH, render, text

from pull_timing import leverage_report
from pull_timing.config import data_dir

TABLES = Path(__file__).resolve().parents[1] / "docs" / "leverage-study" / "tables"
UNPUBLISHED = {"game7", "game7_changes"}  # win chances were dropped from the write-up
HEIGHT = 1180
LEFT, RIGHT, TOP, BOTTOM = 130, 1030, 190, 960
QUIET, BAND = "#8c8c8c", "#eef1f4"
FONT = "Segoe UI, Arial, sans-serif"


class Plot:
    """Turns data values into places on the page, and collects what is drawn."""

    def __init__(self, xs: tuple[float, float], ys: tuple[float, float]) -> None:
        self.xs, self.ys, self.parts = xs, ys, []

    def x(self, value: float) -> float:
        return LEFT + (value - self.xs[0]) / (self.xs[1] - self.xs[0]) * (RIGHT - LEFT)

    def y(self, value: float) -> float:
        return BOTTOM - (value - self.ys[0]) / (self.ys[1] - self.ys[0]) * (BOTTOM - TOP)

    def line(self, start: tuple[float, float], end: tuple[float, float], color: str,
             width: float = 1, dashes: str = "") -> None:  # fmt: skip
        dash = f' stroke-dasharray="{dashes}"' if dashes else ""
        self.parts.append(
            f'<line x1="{self.x(start[0]):.1f}" y1="{self.y(start[1]):.1f}" '
            f'x2="{self.x(end[0]):.1f}" y2="{self.y(end[1]):.1f}" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round"{dash}/>')  # fmt: skip

    def shape(self, points: list[tuple[float, float]], fill: str) -> None:
        places = " ".join(f"{self.x(a):.1f},{self.y(b):.1f}" for a, b in points)
        self.parts.append(f'<polygon points="{places}" fill="{fill}"/>')

    def dot(self, x: float, y: float, color: str, size: float = 7, shift: float = 0) -> None:
        self.parts.append(
            f'<circle cx="{self.x(x) + shift:.1f}" cy="{self.y(y):.1f}" r="{size}" '
            f'fill="{color}" stroke="{SURFACE}" stroke-width="2"/>')  # fmt: skip

    def label(self, x: float, y: float, words: str, size: int = 21, fill: str = INK,
              weight: int = 400, anchor: str = "start", dx: float = 0, dy: float = 0) -> None:  # fmt: skip
        words = text((self.x(x) + dx, self.y(y) + dy), words, size, fill, weight, anchor)
        self.parts.append(words)

    def clear_label(self, *args: object, **kwargs: object) -> None:
        """A label with a white edge, so lines behind it do not cut through the words."""
        self.label(*args, **kwargs)
        self.parts[-1] = self.parts[-1].replace(
            "<text ", f'<text paint-order="stroke" stroke="{SURFACE}" stroke-width="6" ', 1)

    def grid(self, ticks: list[float], x_ticks: list[float]) -> None:
        for tick in ticks:
            self.line((self.xs[0], tick), (self.xs[1], tick), GRID)
            words = "0" if tick == 0 else f"{tick:+g}".replace("-", "−")
            self.label(self.xs[0], tick, words, 19, SOFT, anchor="end", dx=-14, dy=7)
        for tick in x_ticks:
            words = f"{tick:g}".replace("-", "−")
            self.label(tick, self.ys[0], words, 19, SOFT, anchor="middle", dy=30)

    def finish(self, title: str, subtitle: list[str], below: str, notes: list[str]) -> str:
        head = [text((50, 72), title, 38, weight=700)]
        head += [text((50, 112 + 31 * i), words, 23, SOFT) for i, words in enumerate(subtitle)]
        foot = [text(((LEFT + RIGHT) / 2, BOTTOM + 62), below, 21, INK, 600, "middle")]
        notes = [*notes, "Independent analysis, not an MLB product. December 2026."]
        foot += [text((50, BOTTOM + 104 + 26 * i), words, 19, SOFT)
                 for i, words in enumerate(notes)]  # fmt: skip
        foot += [
            text((50, HEIGHT - 36), "The information used here was obtained free of charge from "
                 "and is copyrighted by Retrosheet. Interested", 17, SOFT),
            text((50, HEIGHT - 14), "parties may contact Retrosheet at “www.retrosheet.org”.", 17,
                 SOFT),
        ]  # fmt: skip
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
                f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="{FONT}">'
                f'<rect width="100%" height="100%" fill="{SURFACE}"/>'
                f'{"".join([*head, *self.parts, *foot])}</svg>')  # fmt: skip


def read(name: str) -> pl.DataFrame:
    return pl.read_csv(TABLES / f"{name}.csv")


def leverage_curve() -> str:
    league = read("curve").filter(pl.col("span") == "2015 to 2025").sort("average_leverage")
    jays = read("jays_pooled").filter(pl.col("band") == "high").row(0, named=True)
    plot = Plot((0, 4.5), (-55, 25))
    plot.shape([(1.5, -55), (4.5, -55), (4.5, 25), (1.5, 25)], BAND)
    plot.grid([-40, -20, 0, 20], [0, 1, 2, 3, 4])
    plot.line((0, 0), (4.5, 0), SOFT, 1.5, "6 4")
    plot.label(1.5, 25, "Big moments", 21, INK, 600, dx=14, dy=30)
    plot.label(0, 25, "Worse than expected", 19, SOFT, dx=10, dy=30)
    plot.label(0, -55, "Better than expected", 19, SOFT, dx=10, dy=-14)
    rows = league.select("average_leverage", "miss", "margin").rows()
    for (a, b, _), (c, d, _) in pairwise(rows):
        plot.line((a, b), (c, d), INK, 2)
    for x, y, margin in rows:
        plot.line((x, y - margin), (x, y + margin), INK, 2)
        plot.dot(x, y, INK)
    x, y, margin = jays["average_leverage"], jays["miss"], jays["margin"]
    plot.line((x, y - margin), (x, y + margin), BLUE, 3)
    plot.dot(x, y, BLUE, 10)
    plot.label(rows[-1][0], rows[-1][1], "All teams", 21, INK, 600, "end", dy=-52)
    plot.label(x, y, "Blue Jays, 2025 and 2026", 21, INK, 600, dx=20, dy=2)
    plot.label(x, y, f"{jays['batters']:,} batters in big moments", 19, SOFT, dx=20, dy=28)
    return plot.finish(
        "Relievers hold up in big moments",
        ["Hitters’ results against relievers compared with what was expected, in wOBA",
         "points (a measure of hitting). All teams are 2015 to 2025."],
        "How much the next batter could swing the game (1 is average)",
        ["Lines show the 95% range. Two seasons are too few to settle the Jays’ case either way."],
    )  # fmt: skip


def spaced(values: list[float], gap: float) -> list[int]:
    """Sideways steps (0, 1, -1, 2 and so on) that keep dots at one position from overlapping."""
    taken: dict[int, list[float]] = defaultdict(list)
    steps = []
    for value in values:
        step = next(s for s in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6)
                    if all(abs(value - other) >= gap for other in taken[s]))  # fmt: skip
        taken[step].append(value)
        steps.append(step)
    return steps


def october_leads() -> str:
    teams = read("october_won").with_columns(
        (pl.col("actual") - pl.col("expected")).alias("extra")).sort("extra")
    is_jays = (pl.col("season") == 2025) & (pl.col("team") == "TOR")
    each = teams["variance"].sum() / teams["chances"].sum()
    most = teams["chances"].max() + 1
    plot = Plot((0, most), (-3, 3))
    edge = [(n / 4, 1.96 * (n / 4 * each) ** 0.5) for n in range(4 * most + 1)]
    plot.shape([*edge, *[(n, -y) for n, y in reversed(edge)]], BAND)
    plot.grid([-2, 0, 2], list(range(2, most + 1, 2)))
    plot.line((0, 0), (most, 0), SOFT, 1.5, "6 4")
    plot.label(0, 3, "Won more than expected", 19, SOFT, dx=10, dy=30)
    plot.label(0, -3, "Won fewer than expected", 19, SOFT, dx=10, dy=-14)
    plot.label(1, 1.96 * (4 * each) ** 0.5, "Shaded: the usual range by chance", 19, SOFT, dy=-26)
    for (games,), group in teams.filter(~is_jays).group_by("chances", maintain_order=True):
        extra = group["extra"].to_list()
        for value, step in zip(extra, spaced(extra, 0.17), strict=True):
            plot.dot(games, value, QUIET, 6, step * 13)
    jays = teams.filter(is_jays).row(0, named=True)
    plot.dot(jays["chances"], jays["extra"], BLUE, 10)
    plot.label(jays["chances"], jays["extra"], "2025 Blue Jays", 21, INK, 700, "end", dx=-18, dy=2)
    plot.label(jays["chances"], jays["extra"], f"{jays['actual']} wins, {jays['expected']:.1f} "
               "expected", 19, SOFT, anchor="end", dx=-18, dy=28)  # fmt: skip
    return plot.finish(
        "The 2025 Jays closed out October leads about as expected",
        ["Wins minus expected wins in games a team led when its starter left.",
         "Each dot is one team’s postseason, 2015 to 2025."],
        "Games led when the starter left",
        ["Expected wins depend on the score, inning, runners, hitters and relievers used."],
    ).replace('font-size="38"', 'font-size="36"')  # fmt: skip


def teams_by_moment() -> str:
    teams = read("teams_2025_2026")
    margins = {r["band"]: r["margin"] for r in read("jays_pooled").iter_rows(named=True)}
    plot = Plot((-50, 50), (-50, 50))
    plot.grid([-40, -20, 0, 20, 40], [-40, -20, 0, 20, 40])
    plot.line((-50, 0), (50, 0), SOFT, 1.5)
    plot.line((0, -50), (0, 50), SOFT, 1.5)
    plot.line((-50, -50), (50, 50), SOFT, 1.5, "6 4")
    plot.label(-50, 50, "Worse in big moments", 21, INK, 600, dx=14, dy=32)
    plot.label(50, -50, "Better in big moments", 21, INK, 600, "end", dx=-14, dy=-18)
    plot.label(50, 50, "Same in both", 19, SOFT, anchor="end", dx=-60, dy=30)
    for row in teams.filter(pl.col("team") != "TOR").iter_rows(named=True):
        plot.dot(row["low_miss"], row["high_miss"], QUIET)
    jays = teams.filter(pl.col("team") == "TOR").row(0, named=True)
    x, y = jays["low_miss"], jays["high_miss"]
    plot.line((x - margins["low"], y), (x + margins["low"], y), BLUE, 2)
    plot.line((x, y - margins["high"]), (x, y + margins["high"]), BLUE, 2)
    plot.dot(x, y, BLUE, 10)
    plot.clear_label(x, y, "Blue Jays", 21, INK, 700, "end", dx=-16, dy=-16)
    return plot.finish(
        "The Jays bullpen sits in the pack, big moment or not",
        ["Up: worse than expected in big moments. Right: worse in ordinary ones.",
         "wOBA points, each team’s relievers, 2025 and 2026."],
        "Ordinary moments: hitters’ results minus expected",
        ["The blue lines are the Jays’ 95% range. Other teams’ ranges are about as wide, so most",
         "of the spread is what chance alone would give."],
    )  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild the leverage study.")
    parser.add_argument("--charts-only", action="store_true", help="redraw from saved tables")
    if not parser.parse_args().charts_only:
        leverage_report.main([])
        TABLES.mkdir(parents=True, exist_ok=True)
        for file in (data_dir() / "results" / "leverage").glob("*.csv"):
            if file.stem not in UNPUBLISHED:
                shutil.copyfile(file, TABLES / file.name)
    charts = {"leverage-curve": leverage_curve(), "october-leads": october_leads(),
              "teams-by-moment": teams_by_moment()}  # fmt: skip
    with ThreadPoolExecutor(len(charts)) as pool:
        list(pool.map(lambda item: render(item[1], item[0], HEIGHT), charts.items()))


if __name__ == "__main__":
    main()
