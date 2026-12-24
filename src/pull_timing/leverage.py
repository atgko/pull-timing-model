"""Do relievers do worse than expected in big moments? Expected wOBA, gaps and their ranges.

The rules come from docs/leverage-study/PREREG.md. Expected wOBA never sees leverage, and uses
ratings from strictly earlier dates.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

from collections.abc import Sequence
from functools import lru_cache
from math import erfc, sqrt
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import bullpen_study as study
from pull_timing import relievers, talent
from pull_timing.baselines import BATTER_DECAY, BATTER_SHRINKAGE, add_park
from pull_timing.results import load_results

Array = np.ndarray
FIT_YEARS = range(2015, 2026)
STUDY_SPAN = range(2015, 2027)
POINT = 0.001
DRAWS, SEED = 2_000, 20261224
TERMS = ["reliever_gap", "hitter_gap", "same_hand", "lefty", "both_left", "park", "home", "level"]
WITHOUT_RELIEVER = TERMS[1:]
GROUPS = ("better", "middle", "worse")


def per_player(results: pl.DataFrame, player: str, role: str) -> pl.DataFrame:
    return results.group_by(
        "season", "date", pl.col(player).alias("player"), pl.col(role).alias("role")
    ).agg(pl.col("woba").sum().alias("woba_sum"), pl.len().cast(pl.Float64).alias("n"))


def add_ratings(rows: pl.DataFrame, results: pl.DataFrame) -> pl.DataFrame:
    """Add reliever_gap, hitter_gap and level, each from strictly earlier dates."""

    def rated(player: str, role: str, in_role: bool, shrinkage: float, decay: float
              ) -> pl.DataFrame:  # fmt: skip
        who = rows.select("season", "date", pl.col(player).alias("player")).unique()
        return talent.rate(
            who.with_columns(pl.lit(in_role).alias("role")), per_player(results, player, role),
            shrinkage, decay,
        ).rename({"player": player})  # fmt: skip

    gap = pl.col("rating") - pl.col("level")
    pitchers = rated("pitcher", "relief", True, relievers.SHRINKAGE, relievers.SEASON_DECAY)
    hitters = rated("batter", "pitcher_batting", False, BATTER_SHRINKAGE, BATTER_DECAY)
    return rows.join(
        pitchers.select("pitcher", "date", "level", gap.alias("reliever_gap")),
        on=["pitcher", "date"], how="left",
    ).join(hitters.select("batter", "date", gap.alias("hitter_gap")), on=["batter", "date"],
           how="left")  # fmt: skip


def quality_group(rows: pl.DataFrame, results: pl.DataFrame) -> pl.DataFrame:
    """Thirds of relievers by rating, with cut points from the season before."""
    relief = results.filter("relief", ~pl.col("pitcher_batting"), pl.col("gametype") == "regular")
    cuts = add_ratings(relief, results).group_by(pl.col("season") + 1).agg(
        pl.col("reliever_gap").quantile(1 / 3).alias("cut_1"),
        pl.col("reliever_gap").quantile(2 / 3).alias("cut_2"),
    )  # fmt: skip
    return rows.join(cuts, on="season", how="left").with_columns(
        pl.when(pl.col("reliever_gap") <= pl.col("cut_1")).then(pl.lit(GROUPS[0]))
        .when(pl.col("reliever_gap") <= pl.col("cut_2")).then(pl.lit(GROUPS[1]))
        .otherwise(pl.lit(GROUPS[2])).alias("group")
    ).drop("cut_1", "cut_2")  # fmt: skip


def load_rows(root: Path) -> pl.DataFrame:
    """Every relief plate appearance from 2015 to 2026 with everything the regression needs."""
    results = load_results(root, range(2014, 2027))
    rows = add_ratings(study.relief_appearances(root, STUDY_SPAN), results)
    same = pl.col("side") == pl.col("throws")
    return quality_group(add_park(rows, results), results).with_columns(
        same.cast(pl.Float64).alias("same_hand"),
        (pl.col("throws") == "L").cast(pl.Float64).alias("lefty"),
        (same & (pl.col("throws") == "L")).cast(pl.Float64).alias("both_left"),
        pl.col("home_batting").cast(pl.Float64).alias("home"),
    ).sort("season", "gid", "pitteam", "pa_number")  # fmt: skip


def design(rows: pl.DataFrame, terms: Sequence[str]) -> Array:
    return np.column_stack([np.ones(rows.height), rows.select(terms).to_numpy()])


class Regression:
    """Expected wOBA. Each season is predicted from the other regular seasons of FIT_YEARS.

    The parts that do not depend on results are worked out once, so refitting is quick.
    """

    def __init__(self, rows: pl.DataFrame, terms: Sequence[str] = TERMS) -> None:
        self.matrix = design(rows, terms)
        season = rows["season"].to_numpy()
        usable = (rows["gametype"] == "regular").to_numpy()
        self.members = {year: np.flatnonzero(season == year) for year in np.unique(season)}
        self.fitted_on = {year: np.flatnonzero(usable & (season == year))
                          for year in self.members if year in FIT_YEARS}  # fmt: skip
        self.inputs = {year: self.matrix[own] for year, own in self.fitted_on.items()}
        self.squares = {year: part.T @ part for year, part in self.inputs.items()}

    def products(self, woba: Array) -> dict[int, Array]:
        return {year: self.inputs[year].T @ woba[own] for year, own in self.fitted_on.items()}

    def predict(self, woba: Array, years: Sequence[int] | None = None,
                products: dict[int, Array] | None = None) -> Array:  # fmt: skip
        """Expected wOBA for every row, or only for some years, with the rest left empty."""
        products = products or self.products(woba)
        result = np.full(len(woba), np.nan)
        for year in years or self.members:
            others = [other for other in self.squares if other != year]
            beta = np.linalg.solve(sum(self.squares[y] for y in others),
                                   sum(products[y] for y in others))  # fmt: skip
            result[self.members[year]] = self.matrix[self.members[year]] @ beta
        return result


def expected(rows: pl.DataFrame, woba: Array, terms: Sequence[str] = TERMS) -> Array:
    return Regression(rows, terms).predict(woba)


def bands_by_game(rows: pl.DataFrame, miss: str = "miss", top: float = study.HIGH_FROM
                  ) -> pl.DataFrame:  # fmt: skip
    """Total miss and batters in high and low leverage, for each team in each game."""
    high, low = pl.col("leverage") >= top, pl.col("leverage") < study.LOW_BELOW
    return rows.group_by("season", "team", "gid").agg(
        pl.col(miss).filter(high).sum().alias("high_sum"), high.sum().alias("high_n"),
        pl.col(miss).filter(low).sum().alias("low_sum"), low.sum().alias("low_n"),
    ).sort("season", "team", "gid")  # fmt: skip


@lru_cache(maxsize=1)
def bootstrap_weights(seed: int, draws: int, games: int) -> Array:
    """How often each game is drawn. Kept, because several tests share the same draws."""
    return np.random.default_rng(seed).poisson(1.0, (draws, games)).astype(np.float32)


def gap_against_others(games: pl.DataFrame, team: str, seed: int = SEED, draws: int = DRAWS
                       ) -> dict[str, float]:  # fmt: skip
    """A team's high minus low gap, less the other teams' gap, with a bootstrap over games."""
    number = games["gid"].rank("dense").to_numpy().astype(int) - 1
    mine = (games["team"] == team).to_numpy()
    weights = bootstrap_weights(seed, draws, int(number.max()) + 1)

    def gap(who: Array) -> tuple[float, Array]:
        total = 0.0, np.zeros(draws)
        for band, sign in (("high", 1), ("low", -1)):
            sums, count = (
                np.bincount(number[who], games[f"{band}_{kind}"].to_numpy()[who].astype(float),
                            number.max() + 1).astype(np.float32)
                for kind in ("sum", "n")
            )  # fmt: skip
            total = (total[0] + sign * float(sums.sum()) / float(count.sum()),
                     total[1] + sign * (weights @ sums) / (weights @ count))  # fmt: skip
        return total

    own, own_draws = gap(mine)
    rest, rest_draws = gap(~mine)
    spread = own_draws - rest_draws
    bottom, top = np.percentile(spread, [2.5, 97.5])
    value, error = own - rest, float(spread.std())
    return {"own_gap": own / POINT, "others_gap": rest / POINT, "difference": value / POINT,
            "low": bottom / POINT, "high": top / POINT, "error": error / POINT,
            "p_value": erfc(abs(value) / error / sqrt(2)),
            "high_batters": int(games["high_n"].to_numpy()[mine].sum())}  # fmt: skip


def group_mean(rows: pl.DataFrame, by: Sequence[str], miss: str = "miss") -> pl.DataFrame:
    """Average miss in points with a 95% margin that treats each game as one unit."""
    games = rows.group_by(*by, "gid").agg(pl.col(miss).sum().alias("s"), pl.len().alias("n"))
    mean = games.group_by(by).agg((pl.col("s").sum() / pl.col("n").sum()).alias("mean"))
    return (
        games.join(mean, on=by)
        .group_by(by)
        .agg(
            pl.col("n").sum().alias("batters"),
            (pl.col("mean").first() / POINT).alias("miss"),
            (1.96 * (pl.col("s") - pl.col("n") * pl.col("mean")).pow(2).sum().sqrt()
             / pl.col("n").sum() / POINT).alias("margin"),
        )
        .sort(by)
    )  # fmt: skip


def team_gaps(games: pl.DataFrame, by: Sequence[str] = ("season", "team")) -> pl.DataFrame:
    """Every team's high minus low gap and its error, in points. Errors treat games as units."""
    by = list(by)
    total = games.group_by(by).agg(pl.col("high_sum", "high_n", "low_sum", "low_n").sum())
    total = total.select(
        *by, pl.col("high_n").alias("N_high"), pl.col("low_n").alias("N_low"),
        (pl.col("high_sum") / pl.col("high_n")).alias("high_miss"),
        (pl.col("low_sum") / pl.col("low_n")).alias("low_miss"),
    )  # fmt: skip
    pull = (
        (pl.col("high_sum") - pl.col("high_n") * pl.col("high_miss")) / pl.col("N_high")
        - (pl.col("low_sum") - pl.col("low_n") * pl.col("low_miss")) / pl.col("N_low")
    )  # fmt: skip
    errors = games.join(total, on=by).group_by(by).agg(pull.pow(2).sum().sqrt().alias("error"))
    return (
        total.join(errors, on=by)
        .with_columns((pl.col("high_miss") - pl.col("low_miss")).alias("gap"))
        .with_columns(pl.col("high_miss", "low_miss", "gap", "error") / POINT)
        .sort(by)
    )


def spread_beyond_chance(gaps: pl.DataFrame, draws: int = 10_000) -> dict[str, float]:
    """How far apart teams really are, once the spread that chance alone gives is taken out."""
    centred = gaps.with_columns((pl.col("gap") - pl.col("gap").mean().over("season")).alias("c"))
    gap, error = centred["c"].to_numpy(), centred["error"].to_numpy()
    seasons = centred["season"].n_unique()
    free = len(gap) - seasons
    observed, chance = (gap**2).sum() / free, (error**2).mean()
    made_up = np.random.default_rng(SEED).normal(0, error, (draws, len(gap)))
    season = centred["season"].rank("dense").to_numpy().astype(int) - 1
    for year in range(seasons):
        own = season == year
        made_up[:, own] -= made_up[:, own].mean(axis=1, keepdims=True)
    by_chance = (made_up**2).sum(axis=1) / free
    return {"observed_sd": sqrt(observed), "chance_sd": sqrt(chance),
            "real_sd": sqrt(max(0.0, observed - chance)),
            "chance_share": min(1.0, chance / observed),
            "p_value": float((1 + (by_chance >= observed).sum()) / (draws + 1))}  # fmt: skip


def correlation(first: pl.DataFrame, second: pl.DataFrame) -> tuple[float, int]:
    """Correlation of team gaps, each against its season's average."""
    relative = (pl.col("gap") - pl.col("gap").mean().over("season")).alias("gap")
    pair = first.with_columns(relative).join(
        second.with_columns(relative), on=["season", "team"], suffix="_2")  # fmt: skip
    return pair.select(pl.corr("gap", "gap_2")).item(), pair.height


def repeats(games: pl.DataFrame) -> pl.DataFrame:
    """Do team gaps in odd games match even games, and does one season match the next?"""
    order = pl.col("gid").str.slice(3).rank("ordinal").over("season", "team")
    odd = games.filter(order % 2 == 1)
    halves = correlation(team_gaps(odd), team_gaps(games.filter(order % 2 == 0)))
    gaps = team_gaps(games)
    years = correlation(gaps, gaps.with_columns(pl.col("season") - 1))
    return pl.DataFrame({"check": ["odd and even games", "one season and the next"],
                         "correlation": [halves[0], years[0]],
                         "pairs": [halves[1], years[1]]})  # fmt: skip


def champions_test(teams: pl.DataFrame, draws: int = 10_000) -> dict[str, float]:
    """Champions against the other playoff teams of the same year.

    teams has one row per playoff team: season, value and champion. Lower values are better.
    """
    rng = np.random.default_rng(SEED)
    actual, made_up = [], np.zeros(draws)
    seasons = teams.partition_by("season")
    for season in seasons:
        value, won = season["value"].to_numpy(), season["champion"].to_numpy()
        against_rest = (value * len(value) - value.sum()) / (len(value) - 1)
        actual.append(float(against_rest[won].item()))
        made_up += rng.choice(against_rest, draws) / len(seasons)
    mean = float(np.mean(actual))
    middle = made_up.mean()
    extreme = np.abs(made_up - middle) >= abs(mean - middle) - 1e-12
    low, high = np.percentile(made_up, [2.5, 97.5])
    return {"champions": len(seasons), "difference": mean, "chance_low": float(low),
            "chance_high": float(high), "better_than_rest": sum(a < 0 for a in actual),
            "p_value": float((1 + extreme.sum()) / (draws + 1))}  # fmt: skip


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm's correction for looking at several comparisons."""
    order = np.argsort(p_values)
    count, running, adjusted = len(p_values), 0.0, [0.0] * len(p_values)
    for place, index in enumerate(order):
        running = max(running, min(1.0, (count - place) * p_values[index]))
        adjusted[index] = running
    return adjusted
