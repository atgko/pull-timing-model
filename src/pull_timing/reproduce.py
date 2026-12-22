"""Command line entry point for the Brill, Deshpande and Wyner reproduction."""

from pathlib import Path

import polars as pl

from pull_timing import brill
from pull_timing.config import data_dir

YEAR = 2017
CSV = Path("raw/brill/retro_final_PA_1990-2020d.csv")
SOURCE = Path("processed/brill_appearances.parquet")
PAPER = (brill.Estimate(13.4, 7.78, 19.0), brill.Estimate(12.5, 5.98, 18.7))
PAPER_COUNTS = {"plate appearances": 108_519, "batters": 691, "pitchers": 315, "starts": 4_860}
PAPER_LONG_STARTS = 4_469


def counts(season: pl.DataFrame) -> dict[str, int]:
    return {
        "plate appearances": season.height,
        "batters": season["BAT_ID"].n_unique(),
        "pitchers": season["PIT_ID"].n_unique(),
        "starts": season.select("GAME_ID", "PIT_ID").n_unique(),
    }


def show(label: str, estimates: tuple[brill.Estimate, brill.Estimate]) -> None:
    cells = "   ".join(f"{e.mean:5.1f} ({e.low:5.1f} to {e.high:5.1f})" for e in estimates)
    print(f"{label:<44}{cells}")


def main() -> int:
    source = data_dir() / SOURCE
    if not source.exists():
        source.parent.mkdir(parents=True, exist_ok=True)
        brill.convert_csv(data_dir() / CSV, source)
    appearances = brill.load_starter_appearances(source)
    passed = False
    print(f"{'':<44}1st to 2nd time         2nd to 3rd time")
    show("Paper", PAPER)
    for strict in (False, True):
        rated = brill.add_quality(appearances, "BAT_ID", "batter_quality", strict=strict)
        rated = brill.add_quality(rated, "PIT_ID", "pitcher_quality", strict=strict)
        eligible = brill.eligible_appearances(rated, YEAR)
        season = brill.long_starts(eligible)
        results = brill.reproduce(season)
        quality = "earlier appearances only" if strict else "as published"
        show(f"Ours, {quality}", results["constrained"])
        show(f"Ours, {quality}, bootstrap", results["bootstrap"])
        if not strict:
            passed = all(
                p.low <= e.mean <= p.high
                for e, p in zip(results["constrained"], PAPER, strict=True)
            )
            sample = counts(eligible)
            kept = counts(season)["starts"]
    for name, expected in PAPER_COUNTS.items():
        print(f"{name}: {sample[name]:,} (paper {expected:,})")
    print(f"starts kept after the 18-batter cut: {kept:,} (paper {PAPER_LONG_STARTS:,})")
    print("PASS" if passed else "FAIL", "- estimates inside the paper's intervals")
    return 0 if passed else 1
