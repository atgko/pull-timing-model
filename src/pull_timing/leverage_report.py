"""Run the whole leverage study and write every table to results/leverage in the data folder.

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import polars as pl

from pull_timing import bullpen_study as study
from pull_timing import feasibility, game7, leverage, october, planted_leverage
from pull_timing.config import data_dir
from pull_timing.plays import read_table
from pull_timing.results import load_results

EDGES = [0.25, 0.5, 0.85, 1.5, 2.0, 3.0]
RECENT = pl.col("season").is_in(study.STUDY_YEARS)
HISTORY = pl.col("season") <= 2025
Tables = dict[str, pl.DataFrame]


def curves(regular: pl.DataFrame) -> Tables:
    """League tables: calibration, the leverage curve, and bands by reliever quality."""
    main = regular.filter(~pl.col("starter_role"))
    span = pl.when(HISTORY).then(pl.lit("2015 to 2025")).otherwise(pl.lit("2026")).alias("span")
    steps = pl.col("leverage").cut(EDGES, left_closed=True).cast(pl.String).alias("step")
    middle = main.group_by(span, steps).agg(pl.col("leverage").mean().alias("average_leverage"))
    tenth = ((pl.col("expected").rank("ordinal") - 1) * 10 // pl.len()).alias("tenth")
    past = main.filter(HISTORY).with_columns(tenth)
    calibration = past.group_by("tenth").agg(
        pl.col("expected").mean(), pl.col("woba").mean().alias("actual")
    ).join(leverage.group_mean(past, ["tenth"]), on="tenth").sort("tenth")  # fmt: skip
    jays = main.filter(RECENT, pl.col("team") == study.JAYS)
    return {
        "calibration": calibration,
        "curve": leverage.group_mean(main.with_columns(span, steps), ["span", "step"])
        .join(middle, on=["span", "step"]).sort("span", "average_leverage"),
        "bands": leverage.group_mean(main.with_columns(span), ["span", "band"]),
        "bands_with_starters": leverage.group_mean(regular.with_columns(span), ["span", "band"]),
        "bands_by_quality": leverage.group_mean(main.with_columns(span), ["span", "group", "band"]),
        "jays_pooled": leverage.group_mean(jays, ["band"]).join(
            jays.group_by("band").agg(pl.col("leverage").mean().alias("average_leverage")),
            on="band"),
        "jays_bands": leverage.group_mean(
            jays, ["season", "band"]),
    }  # fmt: skip


def jays_tests(regular: pl.DataFrame) -> pl.DataFrame:
    """The primary test, the secondary splits and the robustness versions."""
    main = regular.filter(~pl.col("starter_role"), RECENT)
    versions = [("primary", "2025 and 2026", main, study.HIGH_FROM)]
    versions += [("secondary", str(year), main.filter(pl.col("season") == year), study.HIGH_FROM)
                 for year in study.STUDY_YEARS]  # fmt: skip
    versions += [("secondary", f"{group} relievers", main.filter(pl.col("group") == group),
                  study.HIGH_FROM) for group in leverage.GROUPS]  # fmt: skip
    versions += [("robustness", "with starters in relief", regular.filter(RECENT), study.HIGH_FROM),
                 ("robustness", "very high leverage", main, study.VERY_HIGH_FROM)]  # fmt: skip
    return pl.DataFrame([
        {"kind": kind, "test": name, **leverage.gap_against_others(
            leverage.bands_by_game(rows, top=top), study.JAYS)}
        for kind, name, rows, top in versions
    ])  # fmt: skip


def team_tables(regular: pl.DataFrame) -> Tables:
    main = regular.filter(~pl.col("starter_role"))
    games = leverage.bands_by_game(main)
    seasons = leverage.team_gaps(games)
    pooled = leverage.team_gaps(games.filter(RECENT), ["team"]).with_columns(
        (pl.col("gap") - pl.col("gap").mean()).alias("against_average"),
        pl.col("gap").rank("ordinal", descending=True).alias("worst_rank"),
    )  # fmt: skip
    past = games.filter(HISTORY)
    spread = leverage.spread_beyond_chance(seasons.filter(HISTORY))
    return {"team_seasons": seasons, "teams_2025_2026": pooled,
            "spread": pl.DataFrame([spread]), "repeats": leverage.repeats(past)}  # fmt: skip


def october_tables(plays: pl.DataFrame) -> tuple[Tables, pl.DataFrame]:
    """October tables, and the Jays tests in each version."""
    batters, games = october.protecting(plays), october.lead_games(plays)
    led = games.filter("led")
    versions = []
    tables: Tables = {}
    for label, control in (("with relievers-used control", ["relievers"]), ("no control", [])):
        for who, rows in (("relievers", batters.filter(~pl.col("starter_role"))),
                          ("with starters", batters)):  # fmt: skip
            fitted = october.expect(rows, "lost", [*october.LEAD_TERMS, *control])
            versions.append(("leads lost per batter", who, label, fitted, "lost"))
        fitted = october.expect(led, "won", [*october.GAME_TERMS, *control])
        versions.append(("lead conversion", "all games", label, fitted, "won"))
    tests = []
    for test, who, label, fitted, event in versions:
        is_main = bool(label.startswith("with") and who != "with starters")
        tests.append({"kind": "secondary" if is_main else "robustness", "test": test, "who": who,
                      "control": label, **october.one_team(fitted, event, 2025, study.JAYS)})
        if is_main:
            tables["october_" + event] = october.by_team(fitted, event)
    tables["october_ahead"] = pl.DataFrame([october.losses_from_ahead(games, 2025, study.JAYS)])
    tables["october_led"] = october.chances_to_lose(games, 2025, study.JAYS)
    teams = october.playoff_teams(games)
    tables["october_champions"] = (
        tables["october_lost"].select("season", "team", lost="actual", lost_expected="expected")
        .join(tables["october_won"].select("season", "team", won="actual", won_expected="expected",
                                           leads="chances"), on=october.TEAM, how="full",
              coalesce=True)
        .join(teams, on=october.TEAM).group_by("champion")
        .agg(pl.col("lost", "lost_expected", "won", "won_expected", "leads").sum(),
             pl.len().alias("teams")).sort("champion")
    )  # fmt: skip
    tables["playoff_teams"] = teams
    return tables, pl.DataFrame(tests)


def champions_table(regular: pl.DataFrame, teams: pl.DataFrame) -> pl.DataFrame:
    high = regular.filter(~pl.col("starter_role"), HISTORY, pl.col("band") == "high")
    allowed = high.group_by("season", "team").agg(
        (pl.col("miss_any_reliever").mean() / leverage.POINT).alias("value"), pl.len().alias("n"))
    return allowed.join(teams, on=october.TEAM).sort(october.TEAM)


def all_tests(jays: pl.DataFrame, playoffs: pl.DataFrame, tables: Tables,
              champions: dict[str, float]) -> pl.DataFrame:  # fmt: skip
    """The primary test and the ten secondary ones, with Holm's correction on the ten."""
    rows = [(kind, test, p) for kind, test, p in jays.select("kind", "test", "p_value").rows()
            if kind != "robustness"]  # fmt: skip
    rows += [("secondary", f"October {test}", p) for kind, test, p in
             playoffs.select("kind", "test", "p_value").rows() if kind == "secondary"]
    rows += [("secondary", "October losses from ahead", tables["october_ahead"]["p_value"].item()),
             ("secondary", "champions, going in", champions["p_value"]),
             ("secondary", "team gaps beyond chance", tables["spread"]["p_value"].item())]
    table = pl.DataFrame(rows, schema=["kind", "test", "p_value"], orient="row")
    second = table.filter(pl.col("kind") == "secondary")
    return pl.concat([
        table.filter(pl.col("kind") == "primary").with_columns(pl.col("p_value").alias("holm")),
        second.with_columns(pl.Series("holm", leverage.holm(second["p_value"].to_list()))),
    ])  # fmt: skip


def run(root: Path) -> Tables:
    rows = leverage.load_rows(root)
    woba = rows["woba"].to_numpy()
    rows = rows.with_columns(
        pl.Series("expected", leverage.expected(rows, woba)),
        pl.Series("any_reliever", leverage.expected(rows, woba, leverage.WITHOUT_RELIEVER)),
    ).with_columns((pl.col("woba") - pl.col("expected")).alias("miss"),
                   (pl.col("woba") - pl.col("any_reliever")).alias("miss_any_reliever"))  # fmt: skip
    regular = rows.filter(pl.col("gametype") == "regular")
    plays = october.load_plays(root)
    playoff_tables, playoff_tests = october_tables(plays)
    tables = {**curves(regular), **team_tables(regular), **playoff_tables,
              "jays": jays_tests(regular), "october_jays": playoff_tests}  # fmt: skip
    going_in = champions_table(regular, tables["playoff_teams"])
    champions = leverage.champions_test(going_in)
    players = read_table(root, 2025, "allplayers")
    game = game7.play_by_play(plays, players, game7.GAME)
    return tables | {
        "champions": going_in, "champions_test": pl.DataFrame([champions]),
        "tests": all_tests(tables["jays"], playoff_tests, tables, champions),
        "game7": game, "game7_changes": game.filter("new_pitcher"),
        "turning_points": october.turning_points(plays, game7.names(players), 2025, study.JAYS),
        "jays_october_outings": game7.outings(plays, players, study.JAYS, 2025),
    }  # fmt: skip


def planted(root: Path) -> pl.DataFrame:
    relief = load_results(root, feasibility.RATE_YEARS).filter(
        "relief", ~pl.col("pitcher_batting"), pl.col("gametype") == "regular")
    rows = leverage.load_rows(root).drop("woba", "kind")
    return planted_leverage.check(rows, feasibility.league_rates(relief))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the leverage study and save its tables.")
    parser.add_argument("--planted", action="store_true",
                        help="only test the pipeline on made-up results")  # fmt: skip
    args = parser.parse_args(argv)
    root = data_dir()
    folder = root / "results" / "leverage"
    folder.mkdir(parents=True, exist_ok=True)
    tables = {"planted": planted(root)} if args.planted else run(root)
    with pl.Config(tbl_cols=20, tbl_rows=40, tbl_width_chars=200, float_precision=3):
        for name, table in tables.items():
            table.write_csv(folder / f"{name}.csv", float_precision=5)
            if table.height <= 40:
                print(name, table)
    return 0
