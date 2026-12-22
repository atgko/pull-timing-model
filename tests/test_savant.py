"""Offline tests: every response is synthetic, and nothing contacts Savant."""

from datetime import date, timedelta

import httpx
import polars as pl
import pytest

from pull_timing import cli, config, savant

DAY = date(2025, 4, 1)


def make_csv(day=DAY, rows=3, drop=(), **overrides):
    columns = sorted(savant.REQUIRED_COLUMNS - set(drop))
    base = {"game_pk": "1", "game_date": day.isoformat(), "game_type": "R", "at_bat_number": "1"}
    lines = [
        ",".join({**base, "pitch_number": str(n), **overrides}.get(c, "") for c in columns)
        for n in range(rows)
    ]
    return ("\ufeff" + "\n".join([",".join(columns), *lines]) + "\n").encode()


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def echo_day(request):
    return httpx.Response(
        200, content=make_csv(date.fromisoformat(request.url.params["game_date_gt"]))
    )


def test_request_asks_for_one_day_and_game_type():
    params = savant.request_params(DAY, "postseason")
    assert params["game_date_gt"] == params["game_date_lt"] == "2025-04-01"
    assert params["hfGT"] == "F|D|L|W|"


def test_parse_keeps_text_and_handles_byte_order_mark():
    frame = savant.parse_day(make_csv(), DAY, "regular")
    assert frame.height == 3
    assert set(frame.dtypes) == {pl.String}
    assert set(frame.columns) == savant.REQUIRED_COLUMNS


def test_parse_accepts_day_without_games():
    assert savant.parse_day(make_csv(rows=0), DAY, "regular").height == 0


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "not a readable CSV"),
        (b"<html>Service unavailable</html>", "missing columns"),
        (b"error\nquery timed out\n", "missing columns"),
        (make_csv(drop=["release_speed"]), "release_speed"),
        (make_csv(rows=savant.ROW_CAP), "cap"),
        (make_csv(day=date(2025, 4, 2)), "other dates"),
        (make_csv(game_type="S"), "other game types"),
        (make_csv(pitch_number="1"), "duplicate"),
    ],
)
def test_parse_rejects_bad_responses(content, message):
    with pytest.raises(savant.SavantError, match=message):
        savant.parse_day(content, DAY, "regular")


def test_fetch_retries_temporary_failures_with_longer_waits():
    replies = iter(
        [httpx.Response(503), httpx.ConnectError("down"), httpx.Response(200, text="ok")]
    )

    def handler(request):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    waits = []
    assert savant.fetch_day(client_for(handler), DAY, "regular", waits.append) == b"ok"
    assert waits == [10.0, 20.0]


@pytest.mark.parametrize(("status", "calls"), [(403, 1), (429, savant.MAX_ATTEMPTS)])
def test_fetch_stops_on_refusal_and_gives_up_eventually(status, calls):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(status)

    with pytest.raises(savant.SavantError, match=str(status)):
        savant.fetch_day(client_for(handler), DAY, "regular", lambda _: None)
    assert len(seen) == calls


def test_pull_caches_pauses_and_resumes(tmp_path):
    waits = []
    end = DAY + timedelta(days=2)
    args = (client_for(echo_day), tmp_path, DAY, end, "regular", 5.0, waits.append, lambda _: None)

    first, second = savant.pull_days(*args), savant.pull_days(*args)

    assert first == savant.PullSummary(downloaded=3, cached=0, rows=9)
    assert second == savant.PullSummary(downloaded=0, cached=3, rows=0)
    assert len(waits) == 2 and min(waits) >= 5.0
    assert f"pulled-{date.today()}" in savant.cached_file(tmp_path, DAY, "regular").name
    assert savant.count_games(tmp_path, DAY, end + timedelta(days=1)) == (1, 1)


def test_bad_response_is_never_cached(tmp_path):
    client = client_for(lambda _: httpx.Response(200, text="<html></html>"))
    with pytest.raises(savant.SavantError):
        savant.pull_days(client, tmp_path, DAY, DAY)
    assert list(tmp_path.rglob("*.parquet")) == []


def test_pull_refuses_unfinished_day(tmp_path):
    with pytest.raises(ValueError, match="before today"):
        savant.pull_days(client_for(echo_day), tmp_path, date.today(), date.today())


def test_data_dir_can_be_overridden(monkeypatch, tmp_path):
    monkeypatch.setenv(config.DATA_DIR_ENV, str(tmp_path))
    assert config.data_dir() == tmp_path
    monkeypatch.delenv(config.DATA_DIR_ENV)
    assert config.data_dir() == config.DEFAULT_DATA_DIR


@pytest.fixture
def offline_cli(monkeypatch, tmp_path):
    real_client = httpx.Client
    monkeypatch.setenv(config.DATA_DIR_ENV, str(tmp_path))
    monkeypatch.setattr(savant.time, "sleep", lambda _: None)

    def use(handler):
        monkeypatch.setattr(
            cli.httpx, "Client", lambda **_: real_client(transport=httpx.MockTransport(handler))
        )

    return use


def test_cli_pulls_range_and_reports_status(offline_cli, capsys):
    offline_cli(echo_day)
    assert cli.main(["days", "2025-04-01", "2025-04-01"]) == 0
    assert "1 days pulled" in capsys.readouterr().out
    assert cli.main(["status"]) == 0
    assert "2025: 1 of 2430 scheduled games, 194 days not pulled" in capsys.readouterr().out


def test_cli_season_reports_failure(offline_cli, capsys):
    offline_cli(lambda _: httpx.Response(403))
    assert cli.main(["season", "2025"]) == 1
    assert "HTTP 403" in capsys.readouterr().err


@pytest.mark.parametrize(
    "extra", [["2025-04-01", "2025-04-01", "--delay", "0"], ["2025-04-02", "2025-04-01"]]
)
def test_cli_rejects_unsafe_arguments(extra):
    with pytest.raises(SystemExit):
        cli.main(["days", *extra])
