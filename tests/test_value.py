"""Tests for decision value, the pull point and the planted-effect test, on made-up starts."""

from datetime import date

import numpy as np
import polars as pl
import pytest
from test_features import appearance, league
from test_outcome import simulated

from pull_timing import features, hooks, multinomial, outcome, planted, relief, value
from pull_timing.plays import KINDS

LATE = "batters_late"
CHOICES = value.Choices(cost_runs=0.02, cap=3)
BLOCKS = outcome.WITHOUT_DAY


def values(*runs, pulled_at=None, projected=0, gid="g1"):
    """One start with a value at each batter. The last few can be projections past the exit."""
    real = len(runs) - projected
    return pl.DataFrame({
        "gid": gid, "pitteam": "B", "starter": "ace", "pa_number": range(10, 10 + len(runs)),
        "pulled": [i == pulled_at for i in range(len(runs))],
        "projected": [max(0, i - real + 1) for i in range(len(runs))], "value": runs,
        "batters": 2.0,
    })  # fmt: skip


def timing(*args, **kwargs):
    return value.pull_timing(values(*args, **kwargs), CHOICES).row(0, named=True)


def test_late_pull_counts_batters_after_the_model():
    row = timing(0.0, 0.05, 0.05, 0.05, pulled_at=3)
    assert (row["batters_late"], row["projected"], row["from_the_start"]) == (2, False, False)


def test_value_must_clear_the_bullpen_cost():
    assert timing(0.01, 0.01, 0.05, pulled_at=2)["batters_late"] == 0


def test_early_pull_is_counted_past_the_exit():
    row = timing(0.0, 0.0, 0.0, 0.05, 0.05, pulled_at=1, projected=3)
    assert (row["batters_late"], row["projected"], row["hit_cap"]) == (-2, True, False)


def test_start_the_model_never_ends_is_early_by_the_cap():
    row = timing(0.0, 0.0, 0.0, 0.0, 0.0, pulled_at=1, projected=3)
    assert (row["batters_late"], row["hit_cap"]) == (-3, True)


def test_complete_game_the_model_agrees_with_is_on_time():
    row = timing(0.0, 0.0, 0.0)
    assert (row["batters_late"], row["hit_cap"]) == (0, False)


def test_model_wanting_him_out_from_the_first_moment_is_marked():
    row = timing(0.05, 0.05, 0.05, pulled_at=2)
    assert (row["batters_late"], row["from_the_start"]) == (2, True)


def test_projection_moves_everything_on():
    exits = pl.DataFrame({
        "pa_number": [20], "pitches": [80], "batters_faced": [20], "lp": [8], "outs_pre": [1],
        "known_lineup": [[f"h{slot}" for slot in range(1, 10)]],
    })  # fmt: skip
    row = value.project(exits, 2).row(1, named=True)
    assert (row["pa_number"], row["pitches"], row["batters_faced"]) == (22, 88, 22)
    assert (row["lp"], row["next_1"], row["next_2"]) == (1, "h1", "h2")
    assert (row["projected"], row["outs_pre"]) == (2, None)


def test_runs_are_lost_for_each_batter_on_the_wrong_side():
    # The cost is 0.02 and two batters are expected, so each edge is half of what is left.
    late = value.runs_lost(values(0.0, 0.12, 0.06, 0.06, pulled_at=3), CHOICES).row(0, named=True)
    assert late["late_runs"] == pytest.approx(0.05 + 0.02)
    assert late["early_runs"] == 0
    early = value.runs_lost(values(0.0, -0.08, -0.04, 0.12, pulled_at=1, projected=2), CHOICES)
    assert early["early_runs"].item() == pytest.approx(0.05 + 0.03)
    assert early["runs_lost"].item() == pytest.approx(0.08)


def test_reach_falls_with_outs():
    frame = pl.DataFrame({"outs_pre": [0, 0, 1, 1, 2, 2], "out_window_batters": [3, 3, 3, 2, 2, 1]})
    reach = value.reach_chances(frame)
    assert reach[:3].tolist() == [[1, 1, 1], [1, 1, 0.5], [1, 0.5, 0]]
    assert reach[3].tolist() == pytest.approx([1, 5 / 6, 0.5])


def window_frame(rng, count, faced=12):
    """Starts of several decision points each, with ordinary players."""
    talent = {name: rng.normal(0, 0.2, count) for name in outcome.STARTER_COLUMNS}
    base = {
        "gid": [f"g{i}" for i in range(count)], "pitteam": "B", "starter": [f"p{i}" for i in
        range(count)], "date": date(2017, 5, 4), "season": 2017, "starter_hand": "R",
        "starter_split": 0.0, "park": 0.0, "vis_home": 1, "lead": 0, "inning": 5, "level": 0.31,
        "out_woba": None, "out_kind": None, "pulled": False, "projected": 0, "outs_pre": 0,
        "pen_rested": 5, "pen_rating": 0.31, "bullpen_pitches_2d": 40.0, "dh_used": True,
        **dict.fromkeys(relief.PEN, 0.0),
        "new_inning": True, "no_hitter": False, "runs": 1, "hits": 3, "free_passes": 1,
        "on_1": False, "on_2": False, "on_3": False,
        **dict.fromkeys(outcome.LEVELS, -1.5),
    } | talent  # fmt: skip
    for step in (1, 2, 3):
        base |= {f"next_{step}_gap": 0.0, f"next_{step}_pitcher": 0.0, f"next_{step}_bats": "L",
                 f"next_{step}_batter_split": 0.0}  # fmt: skip
        base |= {f"next_{step}_batter_{c}": rng.normal(0, 0.2, count) for c in features.COMPONENTS}
    frame = pl.DataFrame(base)
    return pl.concat(
        frame.with_columns(pl.lit(9 + i).alias("pa_number"), pl.lit(9 + i).alias("batters_faced"),
                           pl.lit(36.0 + 4 * i).alias("pitches"), pl.lit(i % 9 + 1).alias("lp"))
        for i in range(faced)
    )  # fmt: skip


def model(shift=0.0):
    """Coefficients that depend on the pitcher's strikeouts, with walks moved by shift."""
    rows = simulated(np.random.default_rng(0), 50)
    _, names = outcome.design_matrix(rows, BLOCKS)
    coefficients = np.zeros((len(names), len(KINDS) - 1))
    coefficients[names.index("starter_k"), 0] = 1.0
    coefficients[:9, 1] = shift
    return outcome.Model(BLOCKS, names, multinomial.Fit(coefficients, np.eye(1)))


def bullpen(shift=0.0, arms=(("L", 2), ("R", 5)), count=0):
    profile = (
        pl.DataFrame(
            [
                {
                    "gid": f"g{i}",
                    "pitteam": "B",
                    "throws": hand,
                    "arms": n,
                    "starter_split": 0.0,
                    **dict.fromkeys(outcome.STARTER_COLUMNS, 0.0),
                }
                for i in range(count)
                for hand, n in arms
            ],
            schema_overrides={"arms": pl.UInt32},
        )
        if count
        else pl.DataFrame(
            schema={
                "gid": pl.String,
                "pitteam": pl.String,
                "throws": pl.String,
                "arms": pl.UInt32,
                "starter_split": pl.Float64,
                **dict.fromkeys(outcome.STARTER_COLUMNS, pl.Float64),
            }
        )
    )
    levels = pl.DataFrame({"date": [date(2017, 5, 4)], **dict.fromkeys(outcome.LEVELS, -1.5)})
    return value.Relief(model(shift), profile, levels)  # fmt: skip


def test_value_is_positive_when_the_bullpen_is_better():
    frame = window_frame(np.random.default_rng(1), 20, faced=2)
    reach = np.ones((4, 3))
    better = value.decision_values(frame, model(), bullpen(-0.5, count=20), reach)["value"]
    worse = value.decision_values(frame, model(), bullpen(0.5, count=20), reach)["value"]
    assert better.mean() > 0 > worse.mean()
    assert better.len() == 40


def test_average_reliever_is_assumed_when_nobody_is_rested():
    frame = window_frame(np.random.default_rng(2), 5, faced=1)
    known = value.decision_values(frame, model(), bullpen(count=5), np.ones((4, 3)))
    assumed = value.decision_values(frame, model(), bullpen(), np.ones((4, 3)))
    assert assumed["value"].to_list() == pytest.approx(known["value"].to_list())


def test_relief_rows_keep_three_batters_per_outing_and_forget_the_starter():
    long = [appearance(2017, 2, f"b{i}", "arm", relief=True, pa_number=50 + i, lp=i + 1)
            for i in range(5)]  # fmt: skip
    earlier = [row | {"relief": True, "lp": 1, "pitcher": "old", "gid": row["gid"] + "r"}
               for row in league((2016,))]  # fmt: skip
    pitchers = [appearance(2016, 1, "p9", "p1", pitcher_batting=True, pa_number=i, lp=9)
                for i in range(9)]  # fmt: skip
    rows = relief.relief_rows(
        pl.DataFrame([row | {"lp": row.get("lp", 1)} for row in league() + earlier + pitchers + long]),
        2017,
    )  # fmt: skip
    assert rows["pitcher"].to_list() == ["arm"] * 3
    assert rows["third_time"].to_list() == [0.0] * 3
    assert outcome.design_matrix(rows, BLOCKS)[0].shape[0] == 3


def test_profile_averages_rested_arms_of_each_hand():
    results = pl.DataFrame(league())
    day = date(2017, 5, 4)
    pool = pl.DataFrame({
        "gid": "g", "pitteam": "B", "date": day, "season": 2017,
        "pitcher": ["p1", "p2", "p3"], "rested": [True, True, False],
    })  # fmt: skip
    relief_results = pl.concat([results, results.with_columns(pl.lit(True).alias("relief"))])
    profile = relief.pen_profile(pool, relief_results)
    assert profile.select("throws", "arms").rows() == [("R", 2)]


def test_resampling_moves_the_fit_a_little():
    rows = simulated(np.random.default_rng(3), 4_000)
    fitted = outcome.fit(rows, BLOCKS)
    refits = list(value.resampled(rows, fitted, 3, np.random.default_rng(4)))
    first = fitted.fitted.coefficients[:, 0]  # strikeouts, the most common result after outs
    gaps = [np.abs(r.fitted.coefficients[:, 0] - first).max() for r in refits]
    assert all(0 < gap < 2 for gap in gaps)


def team_starts(late, season=2017, starters=5):
    """Ten starts per team, split over its starters."""
    return pl.DataFrame([
        {"gid": f"{team}{i}", "pitteam": team, "season": season, "batters_late": value,
         "starter": f"{team}{i % starters}"}
        for team, values in late.items() for i, value in enumerate(values)
    ])  # fmt: skip


def test_teams_are_measured_against_the_league_that_season():
    early = team_starts({"A": [1.0] * 10, "B": [3.0] * 10})
    later = team_starts({"A": [11.0] * 10, "B": [13.0] * 10}, season=2018)
    teams = value.against_league(pl.concat([early, later]), [], LATE)
    assert teams["batters_late"].to_list() == [-1.0, -1.0, 1.0, 1.0]


def test_error_grows_when_a_starter_repeats_and_when_refits_disagree():
    ups_and_downs = [2.0, -2.0] * 5
    alike = value.against_league(team_starts({"A": ups_and_downs}, starters=2), [], LATE)["error"][
        0
    ]
    mixed = value.against_league(team_starts({"A": ups_and_downs}, starters=5), [], LATE)["error"][
        0
    ]
    assert alike > mixed
    best = team_starts({"A": ups_and_downs, "B": ups_and_downs})
    draws = [team_starts({"A": [shift] * 10, "B": [0.0] * 10}) for shift in (-4.0, 4.0)]
    alone = value.against_league(best, [], LATE)["error"]
    assert (value.against_league(best, draws, LATE)["error"] > alone).all()


def test_margin_matches_published_t_values():
    found = pl.DataFrame({"freedom": [5.0, 10.0, 30.0]}).select(value.student(pl.col("freedom")))
    assert found.to_series().to_list() == pytest.approx([2.571, 2.228, 2.042], abs=0.03)


def test_pen_average_counts_arms_and_fills_unknown_pens():
    profile = bullpen(count=1).profile.with_columns(
        pl.when(pl.col("throws") == "L").then(0.7).otherwise(0.0).alias("starter_k")
    )
    frame = pl.DataFrame({"gid": ["g0", "g9"], "pitteam": "B"})
    known, unknown = relief.add_pen(frame, profile).to_dicts()
    assert known["pen_starter_k"] == pytest.approx(0.2)
    assert known["pen_left_share"] == pytest.approx(2 / 7)
    assert (unknown["pen_starter_k"], unknown["pen_left_share"]) == (0.0, relief.USUAL_LEFT_SHARE)


def test_seasons_combine_after_each_is_set_against_its_own_league():
    early = team_starts({"A": [1.0] * 10, "B": [3.0] * 10})
    later = team_starts({"A": [11.0] * 10, "B": [13.0] * 10}, season=2018)
    teams = value.against_league(pl.concat([early, later]), [], LATE, ("pitteam",))
    assert teams.select("pitteam", "starts", LATE).rows() == [("A", 20, -1.0), ("B", 20, 1.0)]


def with_day(plain):
    names = (*plain.names, "day")
    extra = np.vstack([plain.fitted.coefficients, np.full(len(KINDS) - 1, 0.01)])
    return outcome.Model(outcome.WITH_DAY, names, multinomial.Fit(extra, np.eye(1)))


@pytest.fixture
def world():
    rng = np.random.default_rng(5)
    path = window_frame(rng, 300, faced=planted.LONGEST).with_columns(
        pl.format("T{}", pl.col("gid").str.slice(1).cast(pl.Int64) % 6).alias("pitteam")
    )
    rested = simulated(rng, 3_000).with_columns(pl.col("starter").alias("pitcher"))
    pen = bullpen(-0.1, count=300)
    teams = path.select("gid", "pitteam").unique()
    profile = pen.profile.drop("pitteam").join(teams, on="gid")
    pen = value.Relief(pen.model, profile, pen.levels)
    return planted.World(path, rested, pen, model(), with_day(model()), np.ones((4, 3)))


def test_planted_habits_order_teams_correctly(world):
    sees = {f"T{i}": 0.0 for i in range(6)}
    league = planted.simulate(world, CHOICES, sees, np.random.default_rng(6))
    assert league.frame.filter(pl.col("projected") > 0)["projected"].max() == CHOICES.cap
    assert league.seen["kind"].null_count() == 0
    longer = hooks.batters_longer(league.frame.filter(pl.col("projected") == 0))
    planted_by, found_by = (
        dict(table.group_by("pitteam").agg(pl.col(measure).mean()).rows())
        for table, measure in ((league.planted, "habit"), (longer, "batters_longer"))
    )
    early, usual, late = (planted_by[f"T{i}"] + planted_by[f"T{i + 3}"] for i in range(3))
    assert early < usual < late
    # Only 50 starts a team here, so just the two extremes can be told apart.
    assert found_by["T0"] + found_by["T3"] < found_by["T2"] + found_by["T5"]


def test_day_stops_moving_once_the_starter_is_out(world):
    sees = {f"T{i}": 0.0 for i in range(6)}
    frame = planted.simulate(world, CHOICES, sees, np.random.default_rng(6)).frame
    after = frame.filter((pl.col("projected") > 0) | pl.col("pulled"))
    assert after.group_by("gid").agg(pl.col("day").n_unique())["day"].max() == 1


def test_tilt_keeps_chances_adding_to_one():
    chances = np.full((2, len(KINDS)), 1 / len(KINDS))
    tilted = planted.tilt(chances, np.array([0.0, 1.0]))
    assert tilted.sum(axis=1) == pytest.approx(1)
    assert tilted[1, 7] > tilted[0, 7]


def test_command_needs_the_choices_and_reports_each_league(world, monkeypatch, capsys):
    with pytest.raises(SystemExit):
        planted.main([])
    monkeypatch.setattr(planted, "load_world", lambda *_: world)
    monkeypatch.setattr(planted, "LEAGUES", {"half see": (0.0, 3.0)})
    assert planted.main(["--cost", "0.02", "--cap", "3", "--draws", "2"]) == 0
    printed = capsys.readouterr().out
    assert all(f"half see, {measure}: match" in printed for measure in planted.TRUTH)
