"""Gate 1: is the model good enough on seasons it has never seen?

Runs once, on 2024 and 2025 together, after the model is frozen. The rules are the PRD's: a lower
error than every pull rule with a 95% interval clear of zero, and a calibration slope from 0.9 to
1.1. The result is saved with the commit it came from, and a second run is refused.

Without --run-once this is a rehearsal on 2023, which has been seen many times already.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
import json
import subprocess
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import polars as pl

from pull_timing import outcome
from pull_timing.baselines import TRAIN_YEARS, TUNE_YEAR
from pull_timing.config import data_dir

HELD_OUT = (2024, 2025)
SLOPES = (0.9, 1.1)
RULES = ("100 pitches", "third time through", "manager")
RESULT = "gate1.json"


def result_file(root: Path) -> Path:
    return root / "results" / RESULT


def frozen_commit() -> str:
    """The commit in use. Refuses if any file differs from it."""
    repo = Path(__file__).resolve().parents[2]

    def git(*words: str) -> str:
        done = subprocess.run(["git", *words], cwd=repo, capture_output=True, text=True, check=True)
        return done.stdout.strip()

    if git("status", "--porcelain"):
        raise SystemExit("There are uncommitted changes. Commit them first, so the model is fixed.")
    return git("rev-parse", "HEAD")


def score(rows: pl.DataFrame, years: Sequence[int]) -> dict:
    """Fit on the training seasons, predict the given ones and apply the pass marks."""
    train = rows.filter(pl.col("season").is_between(*TRAIN_YEARS))
    model = outcome.fit(train, outcome.WITH_DAY)

    def compare(test: pl.DataFrame) -> list[dict]:
        chances = outcome.predict(test, model)
        return outcome.against_baselines(train, test, chances).to_dicts()

    together = compare(rows.filter(pl.col("season").is_in(years)))
    beats = {
        row["baseline"]: row["gain"] - 1.96 * row["gain_se"] > 0
        for row in together if row["baseline"] in RULES
    }  # fmt: skip
    slope = together[0]["slope"]
    calibrated = SLOPES[0] <= slope <= SLOPES[1]
    return {
        "seasons": list(years),
        "passed": calibrated and all(beats.values()),
        "beats": beats,
        "slope": slope,
        "slope_margin": 1.96 * together[0]["slope_se"],
        "calibrated": calibrated,
        "together": together,
        "each": {str(y): compare(rows.filter(pl.col("season") == y)) for y in years},
    }


def show(result: dict) -> None:
    for row in result["together"]:
        print(f"{row['baseline']:<20} gain {row['gain']:+.2f} ± {1.96 * row['gain_se']:.2f}")
    print(f"slope {result['slope']:.2f} ± {result['slope_margin']:.2f}")
    print(f"beats every rule: {all(result['beats'].values())}, calibrated: {result['calibrated']}, "
          f"passed: {result['passed']}")  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the frozen model on held-out seasons.")
    parser.add_argument("--run-once", action="store_true",
                        help="score 2024 and 2025 for real. This can only be done once.")  # fmt: skip
    args = parser.parse_args(argv)
    root = data_dir()
    if not args.run_once:
        print(f"Rehearsal on {TUNE_YEAR}. Held-out seasons are not loaded.")
        show(score(outcome.load_rows(root), (TUNE_YEAR,)))
        return 0
    file = result_file(root)
    if file.exists():
        raise SystemExit(f"Gate 1 has already been run. The result is in {file}.")
    commit = frozen_commit()
    result = score(outcome.load_rows(root, HELD_OUT[1]), HELD_OUT)
    file.parent.mkdir(parents=True, exist_ok=True)
    record = {"date": date.today().isoformat(), "commit": commit, **result}
    file.write_text(json.dumps(record, indent=2), encoding="utf8")
    show(result)
    return 0
