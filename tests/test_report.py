import json
from datetime import date

import numpy as np
import polars as pl
import pytest

from pull_timing import gate, report


def starts(shift=0.0):
    """Two teams over two seasons. The A's change their code, and one start is a no-hit bid."""
    rows = [
        {"gid": f"{team}{season}{i}", "pitteam": team, "starter": f"{team}{i % 4}",
         "season": season, "date": date(season, 5, 1), "pitches": 100,
         "no_hit_bid": team == "TOR" and season == 2025 and i == 0,
         "batters_longer": (1.0 if team == "TOR" else -1.0) + (50.0 if i == 0 and team == "TOR"
         and season == 2025 else 0.0), "runs_lost": 0.05 + shift * (team == "TOR")}
        for season, other in ((2024, "OAK"), (2025, "ATH")) for team in ("TOR", other)
        for i in range(8)
    ]  # fmt: skip
    return pl.DataFrame(rows)


def test_league_joins_the_as_and_leaves_out_no_hit_bids():
    tables = [starts(), starts(0.01), starts(-0.01)]
    teams = {row["pitteam"]: row for row in report.league(tables, ("pitteam",))}
    assert set(teams) == {"OAK", "TOR"}
    assert teams["TOR"]["starts"] == 15
    assert teams["TOR"]["batters_longer"] < 2
    assert teams["TOR"]["runs_lost_margin"] > 0


def test_random_exits_forget_the_real_ones():
    real = pl.DataFrame({
        "gid": [f"g{i // 10}" for i in range(2_000)], "pitteam": "B",
        "pa_number": [i % 10 for i in range(2_000)], "pulled": [i % 10 == 9 for i in range(2_000)],
    })  # fmt: skip
    made_up = report.random_exits(real, np.random.default_rng(1))
    ends = made_up.group_by("gid").agg(pl.col("pa_number").max(), pl.col("pulled").sum())
    assert ends["pulled"].to_list() == [1] * 200
    assert set(ends["pa_number"]) == set(range(1, 10))


def test_no_team_is_shown_before_gate_1(monkeypatch, tmp_path):
    monkeypatch.setattr(report, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(report, "build", lambda *_: pytest.fail("looked too early"))
    with pytest.raises(SystemExit, match="Gate 1 first"):
        report.main([])


def test_report_is_saved_after_gate_1(monkeypatch, tmp_path):
    file = gate.result_file(tmp_path)
    file.parent.mkdir()
    file.write_text(json.dumps({"passed": False, "slope": 0.8, "commit": "abc", "date": "x"}))
    monkeypatch.setattr(report, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(report, "build", lambda *_: [starts(), starts(0.01), starts(-0.01)])
    assert report.main([]) == 0
    saved = json.loads((file.parent / "league.json").read_text(encoding="utf8"))
    assert saved["gate_1"]["passed"] is False
    assert len(saved["team_seasons"]) == 4
    assert [bid["gid"] for bid in saved["late_no_hit_bids"]] == ["TOR20250"]


def test_rehearsal_uses_made_up_exits(monkeypatch, tmp_path, capsys):
    asked = []

    def build(root, years, draws, rng, made_up=False):
        asked.append((list(years), made_up))
        return [starts(), starts(0.01), starts(-0.01)]

    monkeypatch.setattr(report, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(report, "build", build)
    assert report.main(["--rehearse"]) == 0
    assert asked == [([2022], True)]
    assert "TOR" not in capsys.readouterr().out
