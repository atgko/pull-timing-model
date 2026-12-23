"""What was known at each decision about the starter, the next three hitters and the park.

Every rating uses earlier dates only, and park factors use earlier seasons only.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

from collections.abc import Mapping, Sequence

import polars as pl

from pull_timing import talent
from pull_timing.decisions import WINDOW
from pull_timing.plays import KINDS, SIDE

COMPONENTS = {
    "k": ["strikeout"],
    "bb": ["walk", "hbp"],
    "hr": ["hr"],
    "hit": ["single", "double", "triple"],
}
# Average performance mixed in (plate appearances) and weight kept per season passed, for each
# component. Chosen on 2016 to 2022 by predicting each player's next game. See tune_components().
STARTER_SETTINGS = {
    "k": (60.0, 0.55),
    "bb": (150.0, 0.55),
    "hr": (600.0, 0.7),
    "hit": (300.0, 0.55),
}
BATTER_SETTINGS = {"k": (30.0, 0.55), "bb": (100.0, 0.55), "hr": (150.0, 0.7), "hit": (150.0, 0.7)}
# Individual platoon splits are mostly noise, so they are pulled in much harder. See tune_splits().
RELIEVER_SETTINGS = {"k": (60.0, 0.4), "bb": (100.0, 0.7), "hr": (600.0, 0.85), "hit": (300.0, 0.7)}
SPLIT_SHRINKAGE = {"starter": 2_500.0, "batter": 5_000.0}
SPLIT_DECAY = 0.85
PARK_SEASONS = 3
PARK_SHRINKAGE = 3_000.0  # plate appearances at an average park mixed in
MIN_RATE = 0.001
NAMES = [f"next_{step + 1}" for step in range(WINDOW)]


def logit(rate: pl.Expr) -> pl.Expr:
    """Log-odds. Rates are bounded because some, such as home runs by pitchers, can reach zero."""
    rate = rate.clip(MIN_RATE, 1 - MIN_RATE)
    return (rate / (1 - rate)).log()


def per_game(results: pl.DataFrame, player: str, role: pl.Expr) -> pl.DataFrame:
    """One row per player per date and role, with a count of each component."""
    counts = [pl.col("kind").is_in(kinds).sum().cast(pl.Float64).alias(name)
              for name, kinds in COMPONENTS.items()]  # fmt: skip
    return results.group_by(
        "season", "date", pl.col(player).alias("player"), role.alias("role")
    ).agg(*counts, pl.len().cast(pl.Float64).alias("n"))


def pitcher_games(results: pl.DataFrame) -> pl.DataFrame:
    """Pitchers against real hitters only, so facing pitchers at bat does not flatter anyone."""
    return per_game(results.filter(~pl.col("pitcher_batting")), "pitcher", pl.col("relief"))


def batter_games(results: pl.DataFrame) -> pl.DataFrame:
    return per_game(results, "batter", pl.col("pitcher_batting"))


def component(games: pl.DataFrame, name: str) -> pl.DataFrame:
    return games.select("season", "date", "player", "role", "n", pl.col(name).alias("woba_sum"))


def rate_components(targets: pl.DataFrame, games: pl.DataFrame,
                    settings: Mapping[str, tuple[float, float]], prefix: str
                    ) -> pl.DataFrame:  # fmt: skip
    """Add each component's log-odds gap from the average player in the same role."""
    rated = targets
    for name, (shrinkage, decay) in settings.items():
        one = talent.rate(targets, component(games, name), shrinkage, decay).select(
            "date", "player",
            (logit(pl.col("rating")) - logit(pl.col("level"))).alias(f"{prefix}_{name}"),
        )  # fmt: skip
        rated = rated.join(one, on=["date", "player"], how="left")
    return rated


def tune_components(games: pl.DataFrame, shrinkages: Sequence[float], decays: Sequence[float],
                    role: bool = False) -> dict[str, pl.DataFrame]:  # fmt: skip
    """For each component, the settings that best predict a player's next game."""
    return {
        name: talent.tune(component(games, name), role, shrinkages, decays) for name in COMPONENTS
    }


def kind_levels(results: pl.DataFrame, relief: bool = False) -> pl.DataFrame:
    """Log-odds of each result against an out, before each date, for starters or relievers."""
    faced = results.filter(~pl.col("pitcher_batting"), pl.col("relief") == relief)
    daily = faced.group_by("season", "date").agg(
        *[(pl.col("kind") == kind).sum().cast(pl.Float64).alias(kind) for kind in KINDS],
        pl.len().cast(pl.Float64).alias("n"),
    )
    levels = None
    for kind in KINDS:
        frame = daily.select("season", "date", "n", pl.lit(False).alias("role"),
                             pl.col(kind).alias("woba_sum"))  # fmt: skip
        level = talent.league_level(frame).select("date", pl.col("level").alias(kind))
        levels = level if levels is None else levels.join(level, on="date")
    return levels.select(
        "date", *[(pl.col(k) / pl.col("out")).log().alias(f"level_{k}") for k in KINDS[1:]]
    ).sort("date")


def split_evidence(results: pl.DataFrame, player: str) -> pl.DataFrame:
    """Each player's extra wOBA by date in same-hand matchups, beyond what is typical.

    "Typical" is the average for that pair of hands plus the player's own overall rating. Extra
    wOBA counts forward in same-hand matchups and backward in opposite-hand ones, so the total is
    positive for a player whose results are unusually high against his own hand.
    """
    role = pl.col("relief") if player == "pitcher" else pl.col("pitcher_batting")
    games = results.filter(~pl.col("pitcher_batting")).with_columns(
        pl.col(player).alias("player"), role.alias("role"),
        pl.concat_str("side", "throws").alias("hands"),
        (pl.col("side") == pl.col("throws")).alias("same"),
    ).group_by("season", "date", "player", "role", "hands", "same").agg(
        pl.col("woba").sum().alias("woba_sum"), pl.len().cast(pl.Float64).alias("n")
    )  # fmt: skip
    by_hands = games.select("season", "date", "woba_sum", "n", pl.col("hands").alias("role"))
    levels = talent.league_level(by_hands).select(
        "date", pl.col("role").alias("hands"), pl.col("level").alias("hands_level")
    )
    overall = talent.rate(
        games.select("season", "date", "player", "role").unique(), games, 300.0, 0.7
    ).select("date", "player", "role", (pl.col("rating") - pl.col("level")).alias("own_gap"))
    expected = pl.col("hands_level") + pl.col("own_gap")
    sign = pl.when("same").then(1.0).otherwise(-1.0)
    return (
        games.join(levels, on=["date", "hands"])
        .join(overall, on=["date", "player", "role"])
        .group_by("season", "date", "player")
        .agg(
            (sign * (pl.col("woba_sum") - pl.col("n") * expected)).sum().alias("gap"),
            pl.col("n").sum(),
        )
    )


def rate_splits(targets: pl.DataFrame, evidence: pl.DataFrame, shrinkage: float,
                decay: float = SPLIT_DECAY) -> pl.DataFrame:  # fmt: skip
    """Add half the player's extra same-hand gap in wOBA, pulled toward a typical split.

    evidence comes from split_evidence().
    """
    fade = decay ** (pl.col("season") - evidence["season"].min())
    running = evidence.sort("date").select(
        "player", "date",
        (pl.col("gap") / fade).cum_sum().over("player").alias("gap_total"),
        (pl.col("n") / fade).cum_sum().over("player").alias("n_total"),
    )  # fmt: skip
    return (
        targets.sort("date")
        .join_asof(running, on="date", by="player", strategy="backward",
                   allow_exact_matches=False, check_sortedness=False)
        .with_columns(pl.col("gap_total", "n_total").fill_null(0.0) * fade)
        .with_columns((pl.col("gap_total") / (pl.col("n_total") + shrinkage)).alias("split"))
        .drop("gap_total", "n_total")
    )  # fmt: skip


def tune_splits(evidence: pl.DataFrame, shrinkages: Sequence[float], decays: Sequence[float]
                ) -> pl.DataFrame:  # fmt: skip
    """Error in predicting each player's next game split in the tuning years, lowest first."""
    target = evidence.filter(pl.col("season").is_between(*talent.TUNING_YEARS))
    miss = pl.col("gap") / pl.col("n") - pl.col("split")
    error = (pl.col("n") * miss**2).sum() / pl.col("n").sum()
    rows = [
        {"shrinkage": shrinkage, "decay": decay,
         "error": rate_splits(target, evidence, shrinkage, decay).select(error).item()}
        for decay in decays for shrinkage in shrinkages
    ]  # fmt: skip
    return pl.DataFrame(rows).sort("error")


def park_factors(results: pl.DataFrame, seasons: Sequence[int]) -> pl.DataFrame:
    """wOBA added by each park in each season, from the three seasons before it.

    Compares each home team's games there with the same team's games elsewhere, both sides
    batting, so a good or bad team does not look like a good or bad park.
    """
    regular = results.filter(pl.col("gametype") == "regular", ~pl.col("pitcher_batting"))
    home = pl.when("home_batting").then("batteam").otherwise("pitteam")
    away = pl.when("home_batting").then("pitteam").otherwise("batteam")
    totals = [pl.col("woba").sum().alias("woba_sum"), pl.len().cast(pl.Float64).alias("n")]
    at_home = regular.group_by("season", home.alias("team"), "site").agg(totals)
    on_road = regular.group_by("season", away.alias("team")).agg(
        (pl.col("woba").sum() / pl.len()).alias("elsewhere")
    )
    gaps = at_home.join(on_road, on=["season", "team"]).with_columns(
        (pl.col("woba_sum") - pl.col("n") * pl.col("elsewhere")).alias("gap")
    )
    return pl.concat(
        gaps.filter(pl.col("season").is_between(year - PARK_SEASONS, year - 1))
        .group_by("site")
        .agg((pl.col("gap").sum() / (pl.col("n").sum() + PARK_SHRINKAGE)).alias("park"))
        .with_columns(pl.lit(year, pl.Int32).alias("season"))
        for year in seasons
    )


def rate_hitters(targets: pl.DataFrame, results: pl.DataFrame) -> pl.DataFrame:
    """Rate each hitter in rows of season, date and player, by component and platoon split."""
    roles = results.group_by("season", pl.col("batter").alias("player")).agg(
        pl.col("pitcher_batting").first().alias("role")
    )
    threw = results.select("season", pl.col("pitcher").alias("player")).unique()
    hitters = (
        targets.join(roles, on=["season", "player"], how="left")
        .join(threw.with_columns(pl.lit(True).alias("threw")), on=["season", "player"], how="left")
        # Someone who never batted that season is a pitcher if he pitched.
        .with_columns(pl.coalesce("role", "threw", pl.lit(False)).alias("role"))
        .drop("threw")
    )  # fmt: skip
    hitters = rate_components(hitters, batter_games(results), BATTER_SETTINGS, "batter")
    evidence = split_evidence(results, "batter")
    hitters = rate_splits(hitters, evidence, SPLIT_SHRINKAGE["batter"]).drop("season")
    return hitters.rename({"role": "batter_is_pitcher", "split": "batter_split"})


def add_features(decisions: pl.DataFrame, results: pl.DataFrame, bullpen: pl.DataFrame
                 ) -> pl.DataFrame:  # fmt: skip
    """Join ratings, splits, league level and bullpen state to every decision point.

    Columns for the hitter some steps ahead start with next_1_, next_2_ and next_3_.
    """
    starters = decisions.select("season", "date", pl.col("starter").alias("player")).unique()
    starters = starters.with_columns(pl.lit(False).alias("role"))
    rated = rate_components(starters, pitcher_games(results), STARTER_SETTINGS, "starter")
    rated = rate_splits(rated, split_evidence(results, "pitcher"), SPLIT_SHRINKAGE["starter"])
    frame = decisions.join(
        rated.drop("season", "role").rename({"player": "starter", "split": "starter_split"}),
        on=["date", "starter"], how="left",
    )  # fmt: skip

    hitters = rate_hitters(
        pl.concat(decisions.select("season", "date", pl.col(name).alias("player"))
                  for name in NAMES).unique(),
        results,
    )  # fmt: skip
    for name in NAMES:
        renamed = {c: f"{name}_{c}" for c in hitters.columns if c not in ("date", "player")}
        frame = frame.join(
            hitters.rename(renamed | {"player": name}), on=["date", name], how="left"
        )
    return frame.join(kind_levels(results), on="date", how="left").join(
        bullpen.drop("date", "season"), on=SIDE, how="left"
    )
