"""Tests on small made-up games."""

import zipfile
from datetime import date

import polars as pl
import pytest

from pull_timing import decisions, plays

HOME = [f"h{slot}" for slot in range(1, 10)]


def play(pn, batter_number, pitcher="ace", event="K", **changes):
    """One plate appearance by the home team, three outs per inning unless changed."""
    row = dict.fromkeys(plays.NUMBERS, 0) | dict.fromkeys(plays.TEXT)
    slot = (batter_number - 1) % 9
    row |= dict(zip(plays.LINEUP, HOME, strict=True))
    row |= {
        "gid": "AAA201704030", "date": "20170403", "gametype": "regular", "batteam": "AAA",
        "pitteam": "BBB", "batter": HOME[slot], "pitcher": pitcher, "event": event, "pn": pn,
        "inning": (batter_number - 1) // 3 + 1, "vis_home": 1, "lp": slot + 1, "nump": 4, "pa": 1,
        "outs_pre": (batter_number - 1) % 3, "outs_post": (batter_number - 1) % 3 + 1,
    }  # fmt: skip
    return row | changes


def raw(rows):
    return pl.DataFrame(rows, infer_schema_length=None).with_columns(pl.all().cast(pl.String))


def states(rows):
    return decisions.add_window(
        decisions.add_starter_state(plays.plate_appearances(plays.clean_plays(raw(rows))))
    )


def test_event_partway_through_stays_one_plate_appearance():
    rows = [
        play(1, 1, event="SB2", nump=2, pa=0, outs_post=0),
        play(2, 1, event="S8", nump=3, single=1),
        play(3, 2, event="NP", nump=None, pa=0),
        play(4, 2),
    ]
    result = plays.plate_appearances(plays.clean_plays(raw(rows)))
    assert result["out_pitches"].to_list() == [5, 4]
    assert result["out_woba"].to_list() == [0.87, 0.0]


def test_batter_left_waiting_when_inning_ends_starts_again():
    rows = [play(1, 3, event="CS2", nump=2, pa=0), play(2, 3, inning=2)]
    result = states(rows)
    assert result["out_finished"].to_list() == [False, True]
    assert result["batters_faced"].to_list() == [0, 0]
    assert result["pitches"].to_list() == [0, 2]


def test_intentional_walk_has_no_woba():
    result = states([play(1, 1, event="IW", walk=1, iw=1), play(2, 2, event="W", walk=1)])
    assert result["out_woba"].to_list() == [None, 0.69]


def test_state_never_includes_the_current_batter():
    first = states([play(1, 1, event="HR", hr=1, runs=1), play(2, 2)])
    assert first["hits"].to_list() == [0, 1]
    assert first["runs"].to_list() == [0, 1]


def test_changing_later_plays_leaves_earlier_rows_alone():
    quiet = [play(n, n) for n in range(1, 25)]
    loud = quiet[:14] + [play(n, n, event="HR", hr=1, runs=1) for n in range(15, 25)]
    hands = pl.DataFrame({"id": HOME, "bat": ["L"] * 9})
    throws = pl.DataFrame({"id": ["ace"], "throw": ["L"]})

    def known(rows):
        frame = decisions.select_decisions(decisions.add_upcoming(states(rows), hands, throws))
        return frame.select(pl.exclude("^(out_|flag_).*$")).head(15 - decisions.ORDER_SIZE)

    assert known(quiet).equals(known(loud))


def test_window_stops_at_the_end_of_the_half_inning():
    result = states([play(n, n, event="S", single=1) for n in range(1, 7)])
    assert result["out_window_batters"].to_list() == [3, 2, 1, 3, 2, 1]
    assert result["out_window_woba"].to_list()[:3] == pytest.approx([2.61, 1.74, 0.87])


def test_decisions_run_from_second_time_through_to_the_pull():
    rows = [play(n, n, pitcher="ace" if n <= 20 else "arm") for n in range(1, 28)]
    chosen = decisions.select_decisions(states(rows))
    assert chosen["batters_faced"].to_list() == list(range(9, 21))
    assert chosen["pulled"].to_list() == [False] * 11 + [True]
    assert chosen["time_through"].to_list() == [2] * 9 + [3] * 3
    assert not chosen["flag_mid_batter_exit"].any()


def test_exit_partway_through_a_batter_is_flagged():
    rows = [play(n, n) for n in range(1, 12)]
    rows += [play(12, 12, event="WP", pa=0, outs_post=2), play(13, 12, pitcher="arm")]
    rows += [play(14, 13, pitcher="arm")]
    chosen = decisions.select_decisions(states(rows))
    assert chosen["flag_mid_batter_exit"].all()
    assert chosen["pulled"].sum() == 1


def test_pinch_hitter_after_the_change_is_not_known_beforehand():
    rows = [play(1, 1), play(2, 2, batter="pinch", l2="pinch")]
    hands = pl.DataFrame({"id": [*HOME, "pinch"], "bat": ["L"] * 9 + ["R"]})
    throws = pl.DataFrame({"id": ["ace"], "throw": ["L"]})
    result = decisions.add_upcoming(states(rows), hands, throws)
    assert result["next_1"].to_list() == ["h1", "h2"]
    assert result["same_hand_next_3"].to_list() == [3, 3]


def line(day, pitcher, order, pitches, batters=20, number=0):
    when = date(2017, 4, day)
    return {"gid": f"AAA{when:%Y%m%d}{number}", "date": when, "pitteam": "BBB",
            "pitcher": pitcher, "order": order, "pitches": pitches, "batters": batters}  # fmt: skip


def test_history_uses_only_earlier_outings():
    lines = pl.DataFrame([line(1, "ace", 1, 90), line(6, "ace", 1, 100), line(11, "ace", 1, 80)])
    history = decisions.pitcher_history(lines).sort("starts_before")
    assert history["season_high"].to_list() == [None, 90, 100]
    assert history["usual_pitches"].to_list() == [None, 90.0, 95.0]
    assert history["days_rest"].to_list() == [None, 5, 5]


def test_flags_openers_and_short_starts_before_a_long_absence():
    lines = pl.DataFrame([
        line(1, "hurt", 1, 50, batters=10), line(2, "opener", 1, 20, batters=5),
        line(2, "bulk", 2, 70, batters=18), line(29, "hurt", 1, 90),
    ])  # fmt: skip
    history = decisions.pitcher_history(lines).sort("gid")
    assert history["flag_long_absence"].to_list() == [True, True, False]
    assert history["flag_opener"].to_list() == [False, True, False]


@pytest.mark.parametrize(
    ("before", "expected"),
    [
        ([(2, 20), (2, 25), (2, 15)], True),  # a reliever starting
        ([(2, 20), (2, 60), (2, 15)], False),  # stretched out to 60 pitches
        ([(1, 40), (2, 25)], False),  # half his recent work was starts
        ([(1, 90), (2, 20), (2, 20), (2, 20), (2, 20), (2, 20)], True),  # old starts forgotten
        ([], False),  # first appearance of the season
    ],
)
def test_bullpen_day_uses_only_work_before_the_start(before, expected):
    lines = [line(day, "arm", order, thrown) for day, (order, thrown) in enumerate(before, 1)]
    history = decisions.pitcher_history(pl.DataFrame([*lines, line(20, "arm", 1, 95)]))
    assert history.sort("starts_before")["flag_bullpen_day"].to_list()[-1] is expected


def test_bullpen_counts_recent_days_and_first_game_of_doubleheader():
    lines = pl.DataFrame([
        line(1, "a", 1, 90), line(1, "arm", 2, 40),
        line(3, "b", 1, 90, number=1), line(3, "arm", 2, 25, number=1),
        line(3, "c", 1, 90, number=2), line(3, "arm", 2, 10, number=2),
    ])  # fmt: skip
    use = decisions.bullpen_use(lines).sort("gid")
    assert use["bullpen_pitches_1d"].to_list() == [0, 0, 25]
    assert use["bullpen_pitches_3d"].to_list() == [0, 40, 65]


def test_command_builds_a_season(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "raw" / "retrosheet"
    folder.mkdir(parents=True)
    tables = {
        "plays": raw([play(n, n, "ace" if n < 20 else "arm", top_bot="1") for n in range(1, 28)]),
        "allplayers": pl.DataFrame({"id": [*HOME, "ace"], "bat": "R", "throw": "R"}),
        "gameinfo": pl.DataFrame(
            {"gid": ["AAA201704030"], "site": "X", "usedh": "true", "number": "0",
             "gametype": "regular"}
        ),
    }  # fmt: skip
    with zipfile.ZipFile(folder / "2017csvs__pulled-2026-12-22.zip", "w") as archive:
        for name, table in tables.items():
            archive.writestr(f"2017{name}.csv", table.write_csv())
    with zipfile.ZipFile(folder / "ejections__pulled-2026-12-22.zip", "w") as archive:
        archive.writestr("ejections.csv", "GAMEID,EJECTEE,INNING\nAAA201704030,ace,7\n")
    monkeypatch.setattr(decisions, "data_dir", lambda: tmp_path)
    assert decisions.main(["--first", "2017", "--last", "2017"]) == 0
    assert "11 decision points, 1 starts, 1 pulls" in capsys.readouterr().out
    built = pl.read_parquet(tmp_path / "processed" / "decisions" / "2017.parquet")
    assert built["scheduled_innings"].unique().to_list() == [9]
    assert built["flag_ejected"].all()


@pytest.mark.parametrize(
    ("inning", "pulled", "expected"),
    [(6, True, True), (5, True, True), (3, True, False), (8, True, False), (-1, True, True),
     (6, False, False)],
)  # fmt: skip
def test_ejection_counts_only_if_it_ended_the_start(inning, pulled, expected):
    frame = pl.DataFrame({"gid": "g", "pitteam": "B", "starter": "ace", "inning": [5, 6],
                          "pulled": [False, pulled]})  # fmt: skip
    thrown_out = pl.DataFrame({"gid": ["g"], "person": ["ace"], "ejected_in": [inning]})
    flagged = decisions.flag_ejections(frame, thrown_out)
    assert flagged["flag_ejected"].to_list() == [expected] * 2


def test_missing_ejections_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="ejections"):
        plays.read_ejections(tmp_path)


def test_repeated_rows_are_counted_once():
    rows = [play(n, n) for n in range(1, 4)]
    assert plays.clean_plays(raw(rows + rows)).height == 3


def test_suspended_game_keeps_one_date_and_is_flagged():
    rows = [play(n, n) for n in range(1, 13)]
    rows += [play(n, n, pitcher="arm", date="20170501") for n in range(13, 16)]
    cleaned = plays.clean_plays(raw(rows))
    assert cleaned["date"].n_unique() == 1
    assert plays.pitching_lines(cleaned).height == 2
    assert decisions.select_decisions(states(rows))["flag_suspended_exit"].all()


def test_ordinary_pull_is_not_flagged_as_suspended():
    rows = [play(n, n, pitcher="ace" if n < 13 else "arm") for n in range(1, 16)]
    assert not decisions.select_decisions(states(rows))["flag_suspended_exit"].any()


def test_missing_season_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="2016"):
        plays.read_table(tmp_path, 2016, "plays")
