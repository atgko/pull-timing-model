"""Offline tests with synthetic archives."""

import io
import zipfile

import httpx
import pytest

from pull_timing import retrosheet


def archive(year, name=None):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as file:
        file.writestr(name or f"{year}plays.csv", "gid,event\n")
    return buffer.getvalue()


@pytest.fixture
def serve(monkeypatch, tmp_path):
    real_client = httpx.Client
    monkeypatch.setattr(retrosheet, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(retrosheet.time, "sleep", lambda _: None)

    def use(handler):
        monkeypatch.setattr(
            retrosheet.httpx,
            "Client",
            lambda **_: real_client(transport=httpx.MockTransport(handler)),
        )

    return use


def test_downloads_each_season_once(serve, tmp_path, capsys):
    asked = []

    def handler(request):
        asked.append(request.url.path)
        if request.url.path == "/ejections.zip":
            return httpx.Response(200, content=archive(None, "ejections.csv"))
        return httpx.Response(200, content=archive(request.url.path.split("/")[2]))

    serve(handler)
    for _ in range(2):
        assert retrosheet.main(["--first", "2015", "--last", "2016"]) == 0
    assert asked == [
        "/downloads/2015/2015csvs.zip",
        "/downloads/2016/2016csvs.zip",
        "/ejections.zip",
    ]
    assert retrosheet.ejections_file(tmp_path) is not None
    assert retrosheet.season_file(tmp_path, 2016) is not None


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404),
        httpx.Response(200, content=archive(2015)[:-10]),
        httpx.Response(200, content=archive(1999)),
    ],
)
def test_bad_download_is_not_kept(serve, tmp_path, capsys, response):
    serve(lambda _: response)
    assert retrosheet.main(["--first", "2015", "--last", "2015"]) == 1
    assert "2015" in capsys.readouterr().err
    assert retrosheet.season_file(tmp_path, 2015) is None
