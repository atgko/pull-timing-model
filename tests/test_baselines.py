"""Tests on made-up decision points."""

from datetime import date

import numpy as np
import polars as pl
import pytest
from test_decisions import play, raw

from pull_timing import baselines

NO_MANAGER = np.array([0.0, 1.0, 0.0])


def decision(number, **changes):
    row = {
        "season": 2017, "date": date(2017, 5, 1), "gid": "g1", "pitteam": "B",
        "pa_number": number, "lp": 8, "inning": 5, "starter": "ace", "pulled": False, "pitches": 80,
        "batters_faced": 20, "lead": 0, "out_woba": 0.0, "level": 0.32, "starter_gap": 0.0,
        "out_kind": "out", "vis_home": 1, "park": 0.0, "site": "X", "starter_hand": "R",
        "bullpen_pitches_2d": 40, **{f"next_{n}_bats": "L" for n in (1, 2, 3)},
        "next_1": "h1", "next_2": "h2", "next_3": "h3",
        "next_1_gap": 0.01, "next_2_gap": 0.02, "next_3_gap": 0.03,
        **{f"next_{n}_pitcher": 0.0 for n in (1, 2, 3)},
    }  # fmt: skip
    return row | changes


def window(*rows):
    return baselines.stack_window(pl.DataFrame(list(rows)), NO_MANAGER)


def test_window_keeps_batters_faced_before_a_pull():
    rows = window(
        decision(1, out_woba=0.9), decision(2, out_woba=1.9), decision(3, pulled=True, out_woba=0.5)
    )
    first = rows.filter(pl.col("pa_number") == 1).sort("step")
    assert first["actual"].to_list() == [0.9, 1.9]


def test_window_stops_at_the_end_of_the_inning():
    rows = window(decision(1), decision(2, inning=6))
    assert rows.filter(pl.col("pa_number") == 1).height == 1


def test_window_uses_scheduled_hitters_and_moves_the_count_on():
    start = decision(1, pitches=95, batters_faced=17)
    later = [decision(n, pitches=95, batters_faced=17) for n in (2, 3)]
    rows = window(start, *later).filter(pl.col("pa_number") == 1).sort("step")
    assert rows["batter_gap"].to_list() == [0.01, 0.02, 0.03]
    assert rows["slot"].to_list() == [7, 8, 0]
    assert rows["past_limit"].to_list() == [0.0, 1.0, 1.0]
    assert rows["third_time"].to_list() == [0.0, 1.0, 1.0]
    assert rows["manager_score"][1] == pytest.approx((95 + 95 / 17) / 10)


def simulated(rng, step=0.1, count=20_000):
    third = rng.integers(0, 2, count).astype(float)
    starter, batter = rng.normal(0, 0.03, count), rng.normal(0, 0.03, count)
    actual = 0.32 + starter + batter + step * third + rng.normal(0, 0.3, count)
    return pl.DataFrame({
        "gid": [f"g{i}" for i in range(count)], "pitteam": "B", "pa_number": 1,
        "starter": [f"p{i % 200}" for i in range(count)], "step": 0, "level": 0.32, "slot": rng.integers(0, 9, count),
        "actual": actual, "starter_gap": starter, "batter_gap": batter, "third_time": third,
        "pitcher_batting": (rng.random(count) < 0.05).astype(float),
        "park": rng.normal(0, 0.01, count), "home_batting": rng.integers(0, 2, count).astype(float),
        "past_limit": 0.0 * third + rng.integers(0, 2, count),
        "manager_score": rng.normal(0, 1, count),
    })  # fmt: skip


def test_comparison_finds_a_planted_step():
    rng = np.random.default_rng(1)
    table = baselines.compare(simulated(rng), simulated(rng))
    rows = {row["baseline"]: row for row in table.to_dicts()}
    third = rows["third time through"]
    assert third["effect"] == pytest.approx(100, abs=4 * third["effect_se"])
    assert third["gain"] > 3 * third["gain_se"]
    assert third["slope"] == pytest.approx(1, abs=0.2)
    assert rows["talent only"]["gain"] == 0
    assert abs(rows["100 pitches"]["gain"]) < 4 * rows["100 pitches"]["gain_se"]


def test_logistic_recovers_known_values():
    rng = np.random.default_rng(2)
    design = np.column_stack([np.ones(50_000), rng.normal(size=50_000)])
    chance = 1 / (1 + np.exp(-(design @ [-1.0, 0.7])))
    beta = baselines.fit_logistic(design, (rng.random(50_000) < chance).astype(float))
    assert beta == pytest.approx([-1.0, 0.7], abs=0.05)


def test_logistic_reports_failure_to_converge():
    design = np.column_stack([np.ones(100), np.arange(100.0)])
    with pytest.raises(RuntimeError, match="converge"):
        baselines.fit_logistic(design, (np.arange(100) > 50).astype(float), steps=3)


def test_manager_report_scores_a_perfect_rule():
    frame = pl.DataFrame({"pitches": [80, 90, 100, 110], "lead": [0] * 4,
                          "pulled": [False, False, True, True]})  # fmt: skip
    report = baselines.manager_report(frame, np.array([-9.5, 1.0, 0.0]))
    assert report == {"right": 1.0, "always_stay_right": 0.5, "auc": 1.0}


def results(season, player, role, woba, n):
    return {"season": season, "date": date(season, 4, 3), "gid": f"{player}{season}",
            "player": player, "role": role, "woba_sum": woba * n, "n": float(n)}  # fmt: skip


def test_talent_is_measured_from_the_average_hitter():
    batting = pl.DataFrame(
        [results(year, f"h{i}", False, 0.32, 5000) for year in (2016, 2017) for i in range(1, 4)]
        + [results(year, "ace", True, 0.12, 5000) for year in (2016, 2017)]
    )
    pitching = pl.DataFrame(
        [results(year, "ace", False, 0.32, 5000) for year in (2016, 2017)]
    ).rename({"player": "pitcher", "role": "relief"})
    row = decision(1, next_2="ace", next_3="unknown")
    for name in [key for key in row if key.endswith(("gap", "level", "_pitcher"))]:
        del row[name]
    frame = baselines.add_talent(pl.DataFrame([row]), pitching, batting)
    assert frame["next_1_gap"].item() == pytest.approx(0, abs=1e-6)
    assert frame["next_2_gap"].item() == pytest.approx(-0.2, abs=1e-6)
    assert frame.select("^next_._pitcher$").row(0) == (0.0, 1.0, 0.0)
    assert frame["next_3_gap"].item() == pytest.approx(0, abs=1e-6)
    assert frame["starter_gap"].item() == pytest.approx(0, abs=1e-6)


def test_batting_marks_pitchers_at_bat(monkeypatch):
    rows = [play(1, 1, bat_f="7"), play(2, 2, bat_f="1", event="HR", hr=1)]
    monkeypatch.setattr(baselines, "read_table", lambda *_: raw(rows))
    batting = baselines.load_batting(None, 2017).sort("player")
    assert batting["role"].to_list() == [False, True]
    assert batting["woba_sum"].to_list() == [0.0, 1.94]


@pytest.fixture
def fake_inputs(monkeypatch, tmp_path):
    folder = tmp_path / "processed" / "decisions"
    folder.mkdir(parents=True)
    rng = np.random.default_rng(3)
    for year in range(2015, 2027):
        rows = [
            decision(1, season=year, date=date(year, 5, 1), gid=f"g{year}{i}",
                     starter=f"p{i % 10}", next_1=("p1" if i % 5 == 0 else f"h{i % 7}"),
                     lp=int(rng.integers(1, 10)), pitches=int(rng.integers(60, 120)),
                     batters_faced=int(rng.integers(9, 27)), lead=int(rng.integers(-4, 5)),
                     out_woba=float(rng.random()), pulled=bool(rng.random() < 0.2),
                     gametype="regular", **dict.fromkeys(baselines.EXCLUDE, False))
            for i in range(200)
        ]  # fmt: skip
        frame = pl.DataFrame(rows).drop(
            "level", "starter_gap", "park", "^next_._gap$", "^next_._pitcher$"
        )
        frame.write_parquet(folder / f"{year}.parquet")
    asked = []

    def outings(_, year):
        asked.append(year)
        return pl.DataFrame(
            [results(year, f"p{i}", False, 0.3 + i / 100, 500) for i in range(10)]
        ).rename({"player": "pitcher", "role": "relief"})

    def batting(_, year):
        asked.append(year)
        return pl.DataFrame([results(year, f"h{i}", False, 0.3 + i / 100, 500) for i in range(7)])

    monkeypatch.setattr(baselines, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(baselines.relievers, "load_outings", outings)
    monkeypatch.setattr(baselines, "load_batting", batting)
    monkeypatch.setattr(baselines, "load_results", lambda _, years: asked.extend(years))
    monkeypatch.setattr(
        baselines,
        "park_factors",
        lambda _, years: pl.DataFrame(
            {"season": years, "site": "X", "park": 0.01}, schema_overrides={"season": pl.Int64}
        ),
    )
    return asked


def test_command_never_loads_held_out_seasons(fake_inputs, capsys):
    assert baselines.main([]) == 0
    assert "third time through" in capsys.readouterr().out
    assert max(fake_inputs) == 2023
    seasons = baselines.load_inputs(baselines.data_dir())[0]["season"]
    assert seasons.max() == 2023


def test_tuning_prints_both_tables(fake_inputs, capsys):
    assert baselines.main(["--tune"]) == 0
    printed = capsys.readouterr().out
    assert "starters" in printed and "batters" in printed
