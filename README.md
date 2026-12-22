# Pull-Timing Model

A model that judges whether MLB managers pull starting pitchers too early or too late, reported as "batters early or late" with an uncertainty range. It starts with the Blue Jays and covers all 30 teams, released as a season-end "Wrapped" style report.

Status: planning.

## Setup

Needs [uv](https://docs.astral.sh/uv/). Keep the virtual environment and data outside OneDrive (PowerShell):

```powershell
$env:UV_PROJECT_ENVIRONMENT = "C:/data/pull-timing/.venv"
uv sync --system-certs
uv run pytest
```

Data goes to `C:/data/pull-timing`. Set `PULL_TIMING_DATA` to use another folder.

## Savant pull

Read [docs/terms-log.md](docs/terms-log.md) first. MLB's terms prohibit automated collection.

```powershell
uv run pull-timing-savant days 2025-04-01 2025-04-01
uv run pull-timing-savant season 2017
uv run pull-timing-savant status
```

Requests run one at a time with a pause between them. Finished days are cached, so a stopped run resumes where it left off.
