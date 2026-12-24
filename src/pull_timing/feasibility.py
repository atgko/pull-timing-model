"""How small a big-moment gap could the leverage study detect? Uses no team's results.

Takes the real schedule of relief batters (who pitched, in which game, at what leverage), throws
away what happened, and makes up results from league-wide rates with a known gap planted in the
high-leverage band. Then it runs the planned test and counts how often the gap is found.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import polars as pl

from pull_timing import bullpen_study as study
from pull_timing.config import data_dir
from pull_timing.plays import KINDS, WOBA
from pull_timing.results import load_results

Array = np.ndarray
POINT = 0.001
VALUES = np.array([0.0, 0.0, WOBA["unintentional_walk"], *[WOBA[kind] for kind in KINDS[3:]]])
RATE_YEARS = range(2015, 2025)
# Assumed, not estimated: how far relievers sit from their ratings, and how form varies by day.
PITCHER_SPREAD, DAY_SPREAD = 0.020, 0.030
PLANTED = tuple(range(0, 101, 10))  # wOBA points
SIMS, DRAWS, SEED = 1_000, 2_000, 20261224
POWER = 0.8


@dataclass(frozen=True)
class Schedule:
    """One row per plate appearance in the low and high bands."""

    game: Array
    pitcher: Array
    outing: Array
    high: Array


def league_rates(results: pl.DataFrame) -> Array:
    counts = dict(results.group_by("kind").len().iter_rows())
    rates = np.array([counts.get(kind, 0) for kind in KINDS], dtype=float)
    return rates / rates.sum()


def schedule(rows: pl.DataFrame) -> Schedule:
    used = rows.filter(pl.col("band") != "medium")

    def number(*columns: str) -> Array:
        return used.select(pl.struct(columns).rank("dense")).to_series().to_numpy().astype(int) - 1

    return Schedule(number("gid"), number("pitcher"), number("gid", "pitcher"),
                    (used["band"] == "high").to_numpy())  # fmt: skip


def simulate(plan: Schedule, rates: Array, planted: float, league_error: float,
             seed: Sequence[int], sims: int = SIMS, draws: int = DRAWS
             ) -> dict[str, float]:  # fmt: skip
    """Run the primary test on made-up seasons with a known gap, in wOBA per batter."""
    rng = np.random.default_rng(seed)
    mean = rates @ VALUES
    reached = np.where(VALUES > 0, rates, 0.0)
    cuts = np.cumsum(reached[2:] / reached.sum())
    high, low = plan.high, ~plan.high
    games = plan.game.max() + 1
    sums = np.zeros((2, games, sims))  # wOBA by band, game and simulated season
    truth = np.zeros(sims)
    for sim in range(sims):
        arm = rng.normal(0, PITCHER_SPREAD, plan.pitcher.max() + 1)[plan.pitcher]
        day = rng.normal(0, DAY_SPREAD, plan.outing.max() + 1)[plan.outing]
        expected = mean + arm + day + planted * high
        on_base = rng.random(len(high)) < reached.sum() * np.clip(expected, 0.02, None) / mean
        kind = np.minimum(np.searchsorted(cuts, rng.random(len(high))), len(cuts) - 1)
        woba = np.where(on_base, VALUES[2:][kind], 0.0)
        truth[sim] = planted + arm[high].mean() - arm[low].mean()
        for row, band in enumerate((high, low)):
            sums[row, :, sim] = np.bincount(plan.game[band], woba[band], games)
    # The other teams' gap is estimated too, so it adds noise to the result and to its range.
    noise = rng.normal(0, league_error, sims)
    gaps = sums[0].sum(axis=0) / high.sum() - sums[1].sum(axis=0) / low.sum() - noise
    weights = rng.poisson(1.0, (draws, games)).astype(float)
    faced = [np.bincount(plan.game[band], minlength=games) for band in (high, low)]
    means = [weights @ total / (weights @ n)[:, None] for total, n in zip(sums, faced, strict=True)]
    boot = means[0] - means[1] - noise + rng.normal(0, league_error, (draws, sims))
    bottom, top = np.percentile(boot, [2.5, 97.5], axis=0)
    return {"planted": planted / POINT, "average_found": gaps.mean() / POINT,
            "flagged": ((bottom > 0) | (top < 0)).mean(),
            "range_held_truth": ((bottom <= truth) & (truth <= top)).mean(),
            "half_width": (top - bottom).mean() / 2 / POINT}  # fmt: skip


def detectable(table: pl.DataFrame, power: float = POWER) -> float | None:
    """The planted gap found in the given share of simulations, by straight lines between points."""
    flagged, planted = table["flagged"].to_numpy(), table["planted"].to_numpy()
    if flagged.max() < power:
        return None
    above = int(np.argmax(flagged >= power))
    if above == 0:
        return float(planted[0])
    share = (power - flagged[above - 1]) / (flagged[above] - flagged[above - 1])
    return float(planted[above - 1] + share * (planted[above] - planted[above - 1]))


def counts(rows: pl.DataFrame) -> dict[str, int]:
    high = pl.col("band") == "high"
    return rows.select(
        pl.len().alias("batters"), (pl.col("band") == "low").sum().alias("low"),
        (pl.col("band") == "medium").sum().alias("medium"), high.sum().alias("high"),
        (pl.col("leverage") >= study.VERY_HIGH_FROM).sum().alias("very_high"),
        pl.col("gid").n_unique().alias("games"),
        pl.col("pitcher").filter(high).n_unique().alias("high_arms"),
    ).row(0, named=True)  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Range-width check. Shows no real result.")
    parser.add_argument("--sims", type=int, default=SIMS)
    args = parser.parse_args(argv)
    root = data_dir()
    rates = league_rates(load_results(root, RATE_YEARS).filter(
        "relief", ~pl.col("pitcher_batting"), pl.col("gametype") == "regular"))  # fmt: skip
    # Results are dropped here, before any team is picked out.
    rows = study.relief_appearances(root, study.STUDY_YEARS).drop("woba", "kind")
    regular = rows.filter(pl.col("gametype") == "regular")
    relievers = regular.filter(~pl.col("starter_role"))
    spread = np.sqrt(rates @ VALUES**2 - (rates @ VALUES) ** 2)
    is_jays = pl.col("team") == study.JAYS
    windows = {
        "2025 and 2026": relievers,
        "2025": relievers.filter(pl.col("season") == 2025),
        "2026": relievers.filter(pl.col("season") == 2026),
        "2025 and 2026, with starters": regular,
    }
    size_rows, curve_rows = [], []
    for number, (name, window) in enumerate(windows.items()):
        jays, others = window.filter(is_jays), counts(window.filter(~is_jays))
        league_error = spread * np.sqrt(1 / others["high"] + 1 / others["low"])
        plan = schedule(jays)
        size_rows.append({"window": name, **counts(jays),
                          "high_share": jays.select((pl.col("band") == "high").mean()).item(),
                          "league_high_share": others["high"] / others["batters"]})  # fmt: skip
        curve_rows += [
            {"window": name, **simulate(plan, rates, gap * POINT, league_error,
                                        (SEED, number, gap), args.sims)}
            for gap in PLANTED
        ]  # fmt: skip
    curves = pl.DataFrame(curve_rows)
    found = [curves.filter(pl.col("window") == name) for name in windows]
    sizes = pl.DataFrame(size_rows).with_columns(
        pl.Series("half_width", [curve["half_width"][0] for curve in found]),
        pl.Series("detectable", [detectable(curve) for curve in found]),
    )
    october = rows.filter(pl.col("gametype") != "regular", is_jays, pl.col("season") == 2025)
    october_rows = pl.DataFrame([
        {"window": "October 2025", **counts(october.filter(~pl.col("starter_role")))},
        {"window": "October 2025, with starters", **counts(october)},
    ])  # fmt: skip
    folder = root / "results" / "leverage"
    folder.mkdir(parents=True, exist_ok=True)
    sizes.write_csv(folder / "feasibility_sizes.csv", float_precision=4)
    curves.write_csv(folder / "feasibility_power.csv", float_precision=4)
    october_rows.write_csv(folder / "feasibility_october.csv")
    with pl.Config(tbl_cols=14, tbl_rows=50, tbl_width_chars=170, float_precision=3):
        print(f"spread of one plate appearance: {spread:.3f}")
        print(sizes, october_rows, curves)
    return 0
