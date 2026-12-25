"""Postseason bullpens against other postseason bullpens, 2015 to 2025.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

from collections.abc import Sequence
from math import comb
from pathlib import Path

import numpy as np
import polars as pl

from pull_timing import bullpen_study as study
from pull_timing import leverage, winexp
from pull_timing.baselines import fit_logistic
from pull_timing.plays import SIDE
from pull_timing.results import load_results

YEARS = range(2015, 2026)
ROUNDS = ["wildcard", "divisionseries", "lcs", "worldseries"]
TEAM = ["season", "team"]
RIDGE = 1.0
DRAWS = 10_000
BIG_LEAD = 4
LEAD_TERMS = ["reach", "lead_2", "lead_3", "lead_4", "inning", "outs_pre", "on_1", "on_2", "on_3",
              "hitter"]  # fmt: skip
GAME_TERMS = ["log_odds", "lineup"]


def add_leads(plays: pl.DataFrame) -> pl.DataFrame:
    """Add the fielding team's lead, whether the starter is gone, and whether the lead is lost."""
    lead = pl.when(pl.col("vis_home") == 0).then("home_lead").otherwise(-pl.col("home_lead"))
    chance = pl.when(pl.col("vis_home") == 0).then("home_win").otherwise(1 - pl.col("home_win"))
    changed = (pl.col("pitcher") != pl.col("pitcher").shift(1)).fill_null(False)
    return plays.sort(*SIDE, "pa_number").with_columns(
        lead.alias("lead"), chance.alias("win_chance"),
        (pl.col("pitcher") != pl.col("pitcher").first()).over(SIDE).alias("relief"),
        changed.cast(pl.Int64).cum_sum().over(SIDE).alias("relievers"),
        (pl.col("pitteam") == pl.col("wteam")).alias("won"),
        pl.col("pitteam").replace(study.SAME_TEAM).alias("team"),
    ).with_columns(((pl.col("lead") > 0) & (pl.col("lead") <= pl.col("out_runs"))).alias("lost"))  # fmt: skip


def load_plays(root: Path) -> pl.DataFrame:
    table = winexp.load_table(root)
    plays = pl.concat(
        winexp.add_leverage(winexp.load_state(root, year), table)
        .filter(pl.col("gametype").is_in(ROUNDS)).with_columns(pl.lit(year).alias("season"))
        for year in YEARS
    )  # fmt: skip
    results = load_results(root, range(YEARS.start - 1, YEARS.stop))
    roles = study.starter_roles(
        results.select("gid", "date", "season", "pitcher", "relief").unique())  # fmt: skip
    rated = leverage.add_ratings(plays, results).join(roles, on=["pitcher", "date"], how="left")
    return add_leads(rated).with_columns(
        pl.col("hitter_gap").fill_null(0.0), pl.col("starter_role").fill_null(False)
    )


def protecting(plays: pl.DataFrame) -> pl.DataFrame:
    """Batters faced after the starter left, with a lead to protect."""
    lead, runners = pl.col("lead"), pl.sum_horizontal(pl.col("on_1", "on_2", "on_3").cast(int))
    return plays.filter("relief", lead > 0).with_columns(
        (lead <= runners + 1).cast(int).alias("reach"),  # a home run would tie it or better
        (lead == 2).cast(int).alias("lead_2"), (lead == 3).cast(int).alias("lead_3"),
        (lead >= BIG_LEAD).cast(int).alias("lead_4"),
        pl.col("on_1", "on_2", "on_3").cast(int), pl.col("inning").clip(3, 10),
        (pl.col("hitter_gap") * 10).alias("hitter"),
    )  # fmt: skip


def lead_games(plays: pl.DataFrame) -> pl.DataFrame:
    """One row per team per game: the lead when the starter left, and whether the team won."""
    gone = pl.col("relief")
    return plays.group_by(*TEAM, "gid", maintain_order=True).agg(
        pl.col("lead").filter(gone).first().alias("lead"),
        pl.col("win_chance").filter(gone).first().alias("win_chance"),
        pl.col("won").first().cast(int), pl.col("relievers").max(),
        (pl.col("hitter_gap").mean() * 10).alias("lineup"),
        pl.col("gametype").first(), pl.col("date").first(),
    ).with_columns(
        (pl.col("win_chance") / (1 - pl.col("win_chance"))).log().alias("log_odds"),
        (pl.col("lead") > 0).fill_null(False).alias("led"),
    )  # fmt: skip


def expect(rows: pl.DataFrame, happened: str, terms: Sequence[str]) -> pl.DataFrame:
    """Chance of an event on each row, fitted on every other team's postseason."""
    raw = rows.select(terms).to_numpy().astype(float)
    matrix = np.column_stack([np.ones(len(raw)), (raw - raw.mean(axis=0)) / raw.std(axis=0)])
    outcome = rows[happened].to_numpy().astype(float)
    penalty = np.r_[0.0, np.full(len(terms), RIDGE)]
    number = rows.select(pl.struct(TEAM).rank("dense")).to_series().to_numpy()
    chance = np.empty(len(raw))
    for team in np.unique(number):
        own = number == team
        beta = fit_logistic(matrix[~own], outcome[~own], penalty=penalty)
        chance[own] = 1 / (1 + np.exp(-matrix[own] @ beta))
    return rows.with_columns(pl.Series("chance", chance))


def by_team(rows: pl.DataFrame, happened: str) -> pl.DataFrame:
    return rows.group_by(TEAM).agg(
        pl.len().alias("chances"), pl.col(happened).cast(int).sum().alias("actual"),
        pl.col("chance").sum().alias("expected"),
        (pl.col("chance") * (1 - pl.col("chance"))).sum().alias("variance"),
    ).with_columns(ratio=pl.col("actual") / pl.col("expected")).sort(TEAM)  # fmt: skip


def one_team(rows: pl.DataFrame, happened: str, season: int, team: str) -> dict[str, float]:
    """Actual against expected for one team, with a range over games and a two-sided p-value."""
    own = rows.filter(pl.col("season") == season, pl.col("team") == team)
    games = own.group_by("gid", maintain_order=True).agg(
        pl.col(happened).cast(int).sum().alias("actual"), pl.col("chance").sum())
    rng = np.random.default_rng(leverage.SEED)
    actual, chance = games["actual"].to_numpy(), games["chance"].to_numpy()
    weights = rng.poisson(1.0, (DRAWS, len(actual)))
    weights = weights[weights.sum(axis=1) > 0]
    low, high = np.percentile((weights @ actual) / (weights @ chance), [2.5, 97.5])
    made_up = (rng.random((DRAWS, own.height)) < own["chance"].to_numpy()).sum(axis=1)
    total = actual.sum()
    tail = min((made_up <= total).mean(), (made_up >= total).mean())
    ratios = by_team(rows, happened).filter(pl.col("chances") >= own.height / 2)
    return {"chances": own.height, "actual": int(total), "expected": float(chance.sum()),
            "ratio": float(total / chance.sum()), "low": float(low), "high": float(high),
            "teams_compared": ratios.height,
            "teams_lower": ratios.filter(pl.col("ratio") < total / chance.sum()).height,
            "p_value": float(min(1.0, 2 * tail))}  # fmt: skip


def losses_from_ahead(games: pl.DataFrame, season: int, team: str) -> dict[str, float]:
    """How often postseason losses began with a lead when the starter left."""
    losses = games.filter(pl.col("won") == 0).group_by(TEAM).agg(
        pl.len().alias("losses"), pl.col("led").sum().cast(int).alias("ahead")).sort(TEAM)
    is_team = (pl.col("season") == season) & (pl.col("team") == team)
    own, others = losses.filter(is_team).row(0, named=True), losses.filter(~is_team)
    lost, ahead = others["losses"].to_numpy(), others["ahead"].to_numpy()
    rate = ahead.sum() / lost.sum()
    weights = np.random.default_rng(leverage.SEED).poisson(1.0, (DRAWS, len(lost)))
    low, high = np.percentile((weights @ ahead) / (weights @ lost), [2.5, 97.5])
    n, k = own["losses"], own["ahead"]
    tail = float(sum(comb(n, i) * rate**i * (1 - rate) ** (n - i) for i in range(k, n + 1)))
    return {"losses": n, "ahead": k, "other_losses": int(lost.sum()),
            "other_ahead": int(ahead.sum()), "rate": float(rate), "low": float(low),
            "high": float(high), "chance_of_this_many": tail,
            "p_value": min(1.0, 2 * tail)}  # fmt: skip


def chances_to_lose(games: pl.DataFrame, season: int, team: str) -> pl.DataFrame:
    """How often one team and all others led when the starter left, and lost from there."""
    is_team = (pl.col("season") == season) & (pl.col("team") == team)
    who = pl.when(is_team).then(pl.lit(team)).otherwise(pl.lit("others")).alias("who")
    lost = pl.col("won") == 0
    return games.group_by(who).agg(
        pl.len().alias("games"), pl.col("led").sum().alias("led"),
        (pl.col("led") & lost).sum().alias("led_and_lost"), lost.sum().alias("losses"),
    ).sort("who", descending=True)  # fmt: skip


def turning_points(plays: pl.DataFrame, names: pl.DataFrame, season: int, team: str
                   ) -> pl.DataFrame:  # fmt: skip
    """In games lost after the starter left ahead: each time a lead or a tie was given up."""
    own = plays.filter(pl.col("season") == season, pl.col("team") == team, ~pl.col("won"),
                       "relief")  # fmt: skip
    ahead = pl.col("lead").first().over("gid", order_by="pa_number") > 0
    gave_up_tie = (pl.col("lead") == 0) & (pl.col("out_runs") > 0)
    return (
        own.filter(ahead).filter(pl.col("lost") | gave_up_tie)
        .join(names.rename({"id": "pitcher", "name": "pitcher_name"}), on="pitcher", how="left")
        .join(names.rename({"id": "batter", "name": "batter_name"}), on="batter", how="left")
        .sort("date", "pa_number")
        .select("date", "batteam", "inning", "outs_pre", "lead", "out_runs", "out_kind",
                "pitcher_name", "batter_name", "lost")
    )  # fmt: skip


def playoff_teams(games: pl.DataFrame) -> pl.DataFrame:
    """Every postseason team, and whether it won the last World Series game of its season."""
    final = games.filter(pl.col("gametype") == "worldseries", pl.col("won") == 1).sort("date")
    winners = final.group_by("season").agg(pl.col("team").last().alias("winner"))
    return games.select(TEAM).unique().join(winners, on="season").select(
        *TEAM, (pl.col("team") == pl.col("winner")).alias("champion")).sort(TEAM)
