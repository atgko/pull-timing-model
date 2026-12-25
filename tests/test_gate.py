import json

import numpy as np
import polars as pl
import pytest
from test_outcome import simulated

from pull_timing import gate


@pytest.fixture
def asked(monkeypatch, tmp_path):
    """Made-up rows in place of real ones. Records which last season was asked for."""
    seasons = []
    rows = simulated(np.random.default_rng(1), 12_000)
    rows = pl.concat([rows, rows.with_columns(pl.col("season") + 9)])

    def load(_, last=2023):
        seasons.append(last)
        return rows.filter(pl.col("season") <= last)

    monkeypatch.setattr(gate.outcome, "load_rows", load)
    monkeypatch.setattr(gate, "data_dir", lambda: tmp_path)
    return seasons


def test_rehearsal_never_loads_held_out_seasons(asked, tmp_path, capsys):
    assert gate.main([]) == 0
    assert asked == [2023]
    assert "Rehearsal" in capsys.readouterr().out
    assert not gate.result_file(tmp_path).exists()


def test_real_run_is_saved_and_cannot_be_repeated(asked, tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "frozen_commit", lambda: "abc123")
    assert gate.main(["--run-once"]) == 0
    saved = json.loads(gate.result_file(tmp_path).read_text(encoding="utf8"))
    assert (saved["commit"], saved["seasons"]) == ("abc123", [2024, 2025])
    assert set(saved["each"]) == {"2024", "2025"}
    with pytest.raises(SystemExit, match="already been run"):
        gate.main(["--run-once"])
    assert asked == [2025]


@pytest.mark.parametrize(
    ("gain", "slope", "passed"), [(1.0, 1.0, True), (0.1, 1.0, False), (1.0, 0.85, False)]
)
def test_pass_needs_a_clear_gain_and_a_good_slope(monkeypatch, gain, slope, passed):
    names = ("talent only", *gate.RULES)
    table = pl.DataFrame({"baseline": names, "gain": gain, "gain_se": 0.1, "slope": slope,
                          "slope_se": 0.05})  # fmt: skip
    monkeypatch.setattr(gate.outcome, "fit", lambda *_: None)
    monkeypatch.setattr(gate.outcome, "predict", lambda *_: None)
    monkeypatch.setattr(gate.outcome, "against_baselines", lambda *_: table)
    assert gate.score(pl.DataFrame({"season": [2017, 2024]}), (2024,))["passed"] is passed


def test_uncommitted_changes_stop_the_run(monkeypatch):
    class Done:
        stdout = " M file.py"

    monkeypatch.setattr(gate.subprocess, "run", lambda *_, **__: Done)
    with pytest.raises(SystemExit, match="uncommitted"):
        gate.frozen_commit()
    Done.stdout = ""
    assert gate.frozen_commit() == ""
