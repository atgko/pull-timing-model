"""Tests on made-up chances, where the right answer is known."""

import numpy as np
import polars as pl
import pytest

from pull_timing import winexp
from pull_timing.winexp import LEADS, MAX_LEAD, MAX_RUNS, OVER, STATES


def simple_chance(homer=0.1):
    """Every batter homers or makes an out. Runners never matter."""
    chance = np.zeros((STATES, STATES + 1, MAX_RUNS + 1))
    for state in range(STATES):
        outs, runners = divmod(state, 8)
        chance[state, outs * 8, 1 + runners.bit_count()] += homer
        chance[state, state + 8 if outs < 2 else OVER, 0] += 1 - homer
    return chance


@pytest.fixture(scope="module")
def table():
    chance = simple_chance()
    home = winexp.win_table(chance)
    return winexp.Table(home, winexp.swings(chance, home), 0.05)


def test_equal_teams_start_even(table):
    assert table.home[0, 0, 0, 0, MAX_LEAD] == pytest.approx(0.5, abs=1e-6)


def test_bottom_of_ninth_tied_matches_hand_calculation(table):
    """Two outs, tied: win now with a homer, otherwise a coin flip in extra innings."""
    assert table.home[0, 8, 1, 16, MAX_LEAD] == pytest.approx(0.1 + 0.9 * 0.5, abs=1e-6)


def test_swing_matches_hand_calculation(table):
    now = 0.55
    expected = 0.1 * (1 - now) + 0.9 * (now - 0.5)
    assert table.swing[0, 8, 1, 16, MAX_LEAD] == pytest.approx(expected, abs=1e-6)


def test_trailing_home_team_loses_when_last_out_is_made(table):
    down_one = table.home[0, 8, 1, 16, MAX_LEAD - 1]
    tied_with_two_outs = table.home[0, 8, 1, 16, MAX_LEAD]
    assert down_one == pytest.approx(0.1 * tied_with_two_outs, abs=1e-6)


def test_more_lead_never_hurts_the_home_team(table):
    assert (np.diff(table.home, axis=-1) >= -1e-9).all()
    assert ((table.home >= -1e-9) & (table.home <= 1 + 1e-9)).all()


def test_blowouts_matter_less_than_close_games(table):
    late = table.swing[0, 8, 0, 0]
    assert late[MAX_LEAD + 1] > 5 * late[MAX_LEAD + 8]


def rows(**changes):
    base = {"inning": 9, "scheduled": 9, "vis_home": 1, "state": 16, "home_lead": 0, "ghost": 0}
    return pl.DataFrame([base | changes])


def test_seven_inning_games_line_up_with_the_ninth(table):
    full = winexp.add_leverage(rows(), table)
    short = winexp.add_leverage(rows(inning=7, scheduled=7), table)
    assert full["leverage"].item() == pytest.approx(short["leverage"].item())


def test_extra_innings_share_one_entry(table):
    tenth = winexp.add_leverage(rows(inning=10), table)
    twelfth = winexp.add_leverage(rows(inning=12), table)
    assert tenth["home_win"].item() == twelfth["home_win"].item()


def test_transitions_skip_unfinished_innings_and_the_ninth():
    def batter(inning, number, state, outs, runs=0):
        return {"gid": "G", "pitteam": "T", "inning": inning, "scheduled": 9, "pa_number": number,
                "state": state, "outs_pre": state // 8, "out_outs": outs, "out_runs": runs}  # fmt: skip

    frame = pl.DataFrame([
        batter(1, 1, 0, 0, 1), batter(1, 2, 0, 1), batter(1, 3, 8, 1), batter(1, 4, 16, 1),
        batter(2, 5, 0, 1), batter(9, 6, 0, 0, 1),
    ])  # fmt: skip
    with np.errstate(invalid="ignore"):
        chance = winexp.transitions(frame)
    assert chance[0, 0, 1] == pytest.approx(0.5)
    assert chance[0, 8, 0] == pytest.approx(0.5)
    assert chance[16, OVER, 0] == 1.0


def test_leads_run_from_trailing_to_leading():
    assert LEADS[0] == -MAX_LEAD and LEADS[-1] == MAX_LEAD


def test_state_numbers_and_rows_after_the_third_out():
    plays = pl.DataFrame({
        "gid": ["G", "G"], "outs_pre": [2, 3], "on_1": [True, False], "on_2": [False, False],
        "on_3": [True, False], "score_h": [3, 3], "score_v": [1, 1],
    })  # fmt: skip
    games = pl.DataFrame({"gid": ["G"], "site": ["P"], "hometeam": ["A"], "wteam": ["A"],
                          "innings": ["7"], "tiebreaker": ["2"]})  # fmt: skip
    row = winexp.add_state(plays, games)
    assert row.height == 1
    assert row.select("state", "home_lead", "scheduled", "ghost").row(0) == (21, 2, 7, 1)
