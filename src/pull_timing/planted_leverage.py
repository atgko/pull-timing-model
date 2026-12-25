"""Plant a known big-moment gap in made-up seasons and run the leverage pipeline on them.

Real batters, pitchers, ratings and parks are kept. Every result is made up, so no real result can
be seen. The regression is refitted each time, as in the study.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import numpy as np
import polars as pl

from pull_timing import bullpen_study as study
from pull_timing import feasibility, leverage
from pull_timing.feasibility import VALUES

PLANTED = (0, 25, 50)
SIMS = 100
DRAWS = 500
SLOPES = np.array([1.0, 0.9, 0.012, 0.0, 0.005, 1.0, 0.004, 1.0])  # plausible sizes, by term


def make_up(chance: np.ndarray, rates: np.ndarray, luck: np.ndarray, kind_luck: np.ndarray
            ) -> np.ndarray:  # fmt: skip
    """Results at league rates, scaled so that their average is the given wOBA."""
    reached = np.where(VALUES > 0, rates, 0.0)
    cuts = np.cumsum(reached[2:] / reached.sum())
    worth = rates @ VALUES / reached.sum()  # average value of reaching base
    kind = np.minimum(np.searchsorted(cuts, kind_luck), len(cuts) - 1)
    return np.where(luck < chance / worth, VALUES[2:][kind], 0.0)


def check(rows: pl.DataFrame, rates: np.ndarray, sims: int = SIMS) -> pl.DataFrame:
    """rows is what leverage.load_rows returns, with results already dropped."""
    rows = rows.filter(pl.col("gametype") == "regular", ~pl.col("starter_role"))
    base = np.clip(rows.select(leverage.TERMS).to_numpy() @ SLOPES, 0.05, None)
    recent = rows["season"].is_in(study.STUDY_YEARS)
    kept_rows = np.flatnonzero(recent.to_numpy())
    model = leverage.Regression(rows)
    target = recent & (rows["team"] == study.JAYS) & (rows["band"] == "high")
    arms = rows.select(pl.struct("season", "pitcher").rank("dense")).to_series().to_numpy() - 1
    kept = rows.select("season", "team", "gid", "leverage").filter(recent)
    aimed = np.flatnonzero(target.to_numpy())
    season = rows["season"].to_numpy()[aimed]
    found = {planted: [] for planted in PLANTED}
    for sim in range(sims):
        rng = np.random.default_rng((leverage.SEED, sim))
        arm = rng.normal(0, feasibility.PITCHER_SPREAD, arms.max() + 1)[arms]
        chance, luck, kind_luck = base + arm, rng.random(len(base)), rng.random(len(base))
        plain = make_up(chance, rates, luck, kind_luck)
        plain_products = model.products(plain)
        real = kept.with_columns(pl.Series("miss", arm[kept_rows]))
        from_arms = leverage.gap_against_others(leverage.bands_by_game(real), study.JAYS, sim, 2)
        for planted in PLANTED:  # the same luck each time, so only the planted gap differs
            woba = plain.copy()
            woba[aimed] = make_up(chance[aimed] + planted * leverage.POINT, rates, luck[aimed],
                                  kind_luck[aimed])  # fmt: skip
            change = woba[aimed] - plain[aimed]
            products = {
                year: total + model.matrix[aimed[season == year]].T @ change[season == year]
                for year, total in plain_products.items()
            }  # only the planted batters differ, so the rest need not be added up again
            miss = (woba - model.predict(woba, study.STUDY_YEARS, products))[kept_rows]
            games = leverage.bands_by_game(kept.with_columns(pl.Series("miss", miss)))
            result = leverage.gap_against_others(games, study.JAYS, sim, DRAWS)
            true = planted + from_arms["difference"]
            found[planted].append((true, result["difference"],
                                   result["low"] > 0 or result["high"] < 0,
                                   result["low"] <= true <= result["high"]))  # fmt: skip
    names = ["average_true", "average_found", "flagged", "range_held_truth"]
    return pl.DataFrame([
        {"planted": planted, **dict(zip(names, np.array(rows, dtype=float).mean(axis=0),
                                        strict=True)), "sims": sims}
        for planted, rows in found.items()
    ])  # fmt: skip
