"""Tests on simulated window rows with known effects."""

import numpy as np
import polars as pl
import pytest

from pull_timing import form, multinomial, outcome
from pull_timing.plays import KINDS

CHANCES = np.array([0.44, 0.23, 0.08, 0.01, 0.14, 0.05, 0.005, 0.045])


def simulated(rng, count=30_000, same_hand=0.0, step=None):
    """Starters whose strikeout talent is real. same_hand shifts walks against his own hand."""
    levels = np.log(CHANCES[1:] / CHANCES[0])
    talent = rng.normal(0, 0.3, count)
    bats = rng.choice(["L", "R"], count)
    scores = np.zeros((count, len(KINDS)))
    scores[:, 1:] = levels
    scores[:, 1] += talent
    scores[:, 2] += same_hand * (bats == "R")
    kinds = (scores + rng.gumbel(size=scores.shape)).argmax(axis=1)
    frame = {name: rng.normal(0, 0.2, count) for name in outcome.STARTER_COLUMNS[1:]}
    frame |= {name: rng.normal(0, 0.2, count) for name in outcome.HITTER_COLUMNS[:4]}
    frame |= {name: np.full(count, level)
              for name, level in zip(outcome.LEVELS, levels, strict=True)}  # fmt: skip
    return pl.DataFrame(frame | {
        "starter_k": talent, "bats": bats, "starter_hand": ["R"] * count,
        "starter_split": rng.normal(0, 0.005, count), "batter_split": rng.normal(0, 0.002, count),
        "slot": rng.integers(0, 9, count), "pitcher_batting": (rng.random(count) < 0.03).astype(float),
        "third_time": rng.integers(0, 2, count).astype(float),
        "pitches_then": rng.uniform(30, 100, count), "park": rng.normal(0, 0.01, count),
        "home_batting": rng.integers(0, 2, count).astype(float),
        "pen_rested": rng.integers(0, 8, count), "pen_rating": rng.normal(0.31, 0.01, count),
        "bullpen_pitches_2d": rng.integers(0, 150, count).astype(float),
        "kind": [KINDS[k] for k in kinds], "actual": outcome.WEIGHTS[kinds],
        "step": np.zeros(count, int) if step is None else step,
        "season": rng.integers(2015, 2024, count), "level": 0.31,
        "gid": [f"g{i}" for i in range(count)], "pitteam": "B", "pa_number": 1,
        "starter": [f"p{i % 200}" for i in range(count)],
        "starter_gap": -0.1 * talent, "batter_gap": rng.normal(0, 0.03, count),
        "past_limit": rng.integers(0, 2, count).astype(float),
        "manager_score": rng.normal(0, 1, count), "day": rng.normal(0, 0.01, count),
    })  # fmt: skip


def test_weights_line_up_with_results():
    assert dict(zip(KINDS, outcome.WEIGHTS, strict=True))["hr"] == 1.94
    assert outcome.WEIGHTS[:3].tolist() == [0.0, 0.0, 0.69]


def test_model_recovers_talent_and_predicts_the_average():
    rows = simulated(np.random.default_rng(1))
    model = outcome.fit(rows, outcome.VERSIONS["core"])
    assert model.fitted.coefficients[model.names.index("starter_k"), 0] == pytest.approx(1, abs=0.2)
    predicted = outcome.predict(rows, model)
    assert predicted.sum(axis=1) == pytest.approx(1)
    assert (predicted @ outcome.WEIGHTS).mean() == pytest.approx(rows["actual"].mean(), abs=0.003)


def test_only_the_batter_at_hand_is_used_for_fitting():
    rng = np.random.default_rng(2)
    now = simulated(rng, 5_000)
    later = simulated(rng, 5_000, step=np.ones(5_000, int))
    alone = outcome.fit(now, outcome.VERSIONS["core"]).fitted.coefficients
    both = outcome.fit(pl.concat([now, later]), outcome.VERSIONS["core"]).fitted.coefficients
    assert both == pytest.approx(alone)


def test_trial_keeps_a_real_block_and_not_an_empty_one():
    rows = simulated(np.random.default_rng(3), 40_000, same_hand=1.0)
    table = {r["block"]: r for r in outcome.trial(rows, (2023,)).to_dicts()}
    assert table["with handedness"]["gain"] > 3 * table["with handedness"]["gain_se"]
    assert table["with bullpen"]["gain"] < 2 * table["with bullpen"]["gain_se"]


def test_switch_hitter_never_shares_the_starters_hand():
    rows = simulated(np.random.default_rng(4), 10).with_columns(pl.lit("B").alias("bats"))
    assert outcome.handedness(rows)["same_hand"].sum() == 0


def test_offset_moves_probabilities_without_a_coefficient():
    offset = np.log([[2.0, 4.0]])
    chances = multinomial.probabilities(np.zeros((1, 1)), np.zeros((1, 2)), offset)
    assert chances[0] == pytest.approx([1 / 7, 2 / 7, 4 / 7])


def test_blocks_of_rows_do_not_change_the_fit(monkeypatch):
    rows = simulated(np.random.default_rng(5), 3_000)
    whole = outcome.fit(rows, outcome.VERSIONS["core"]).fitted
    monkeypatch.setattr(multinomial, "BLOCK_ROWS", 700)
    parts = outcome.fit(rows, outcome.VERSIONS["core"]).fitted
    assert parts.covariance == pytest.approx(whole.covariance)


def test_command_scores_2023_and_runs_the_trial(monkeypatch, capsys):
    rows = simulated(np.random.default_rng(6), 12_000)
    monkeypatch.setattr(outcome, "load_rows", lambda _: rows)
    assert outcome.main([]) == 0
    printed = capsys.readouterr().out
    assert "third time through" in printed and "actual_woba" in printed
    assert outcome.main(["--trial"]) == 0
    assert "with bullpen" in capsys.readouterr().out


def test_loading_adds_a_day_judged_only_against_training_seasons(monkeypatch, tmp_path):
    rows = simulated(np.random.default_rng(7), 2_000)
    frame = pl.DataFrame({"season": [2017, 2023], "pulled": False} | dict.fromkeys(
        outcome.baselines.EXCLUDE, False))  # fmt: skip
    fitted_on = []
    monkeypatch.setattr(outcome.baselines, "load_inputs", lambda *_: (None, None, None))
    monkeypatch.setattr(outcome, "load_results", lambda *_: None)
    monkeypatch.setattr(outcome.pl, "read_parquet", lambda _: None)
    for name in ("add_talent", "add_park"):
        monkeypatch.setattr(outcome.baselines, name, lambda *_: frame)
    monkeypatch.setattr(outcome.features, "add_features", lambda *_: frame)
    monkeypatch.setattr(outcome.baselines, "manager_design", lambda _: None)
    monkeypatch.setattr(outcome.baselines, "fit_logistic", lambda *_: None)
    monkeypatch.setattr(outcome.baselines, "stack_window", lambda *_: rows.drop("day"))
    faced = rows.with_columns(woba="actual", batter_number=pl.lit(1))
    monkeypatch.setattr(form, "starter_rows", lambda *_: faced)
    monkeypatch.setattr(outcome, "fit", lambda f, _: fitted_on.extend(f["season"].unique()))
    monkeypatch.setattr(outcome, "predict", lambda f, _: np.zeros((f.height, len(KINDS))))
    assert "day" in outcome.load_rows(tmp_path).columns
    assert max(fitted_on) == 2022


def test_loading_never_asks_for_held_out_seasons(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(outcome.baselines, "load_inputs", lambda *_: (None, None, None))
    monkeypatch.setattr(outcome, "load_results", lambda _, years: asked.extend(years))

    class Stop(Exception):
        pass

    def stop(_):
        raise Stop

    monkeypatch.setattr(outcome.pl, "read_parquet", stop)
    with pytest.raises(Stop):
        outcome.load_rows(tmp_path)
    assert max(asked) == 2023
