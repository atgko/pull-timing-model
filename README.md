# Pull-Timing Model

A model of when MLB managers pull their starting pitchers. It reports which teams pull earlier or later than the average manager would in the same spots, and what that timing cost in expected runs, each with an uncertainty range. It starts with the Blue Jays and covers all 30 teams, released as a season-end "Wrapped" style report.

Status: first results are in. Nine of 30 teams differ from the average manager over 2015 to 2025, and the Blue Jays are average ([results](docs/results-2026.md)). The outcome model missed one of its two pass marks ([Gate 1](docs/gate-1.md)).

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

## Reproducing the 2017 result

`uv run pull-timing-reproduce` compares our estimates with Brill, Deshpande and Wyner (2023). It needs `retro_final_PA_1990-2020d.csv` (1.3 GB) from [their repository](https://github.com/snoopryan123/TTO_) in `raw/brill` inside the data folder. The result and its limits are in [docs/reproduction-2017.md](docs/reproduction-2017.md).

## Decision-point dataset

```powershell
uv run pull-timing-retrosheet   # download the season files, 2014 to 2026, and the ejections list
uv run pull-timing-decisions    # build one Parquet file per season, 2015 to 2026
```

Each row is a moment the manager could have pulled the starter, from the start of the second time through the order. Columns starting with `out_` are results and must never be model inputs. Columns starting with `flag_` mark starts to leave out or report separately.

## Reliever ratings

```powershell
uv run pull-timing-relievers          # rate relievers and find who was rested before each game
uv run pull-timing-relievers --tune   # compare rating settings on 2016 to 2022
```

Ratings use only earlier dates. A reliever is in the pool if he pitched in relief for the team in the last 7 days. He counts as rested unless he threw more than 20 pitches since yesterday, more than 35 in three days, or pitched on both of the last two days.

## Baselines

```powershell
uv run pull-timing-baselines          # fit on 2015 to 2022, score on 2023
uv run pull-timing-baselines --tune   # compare talent settings on 2016 to 2022
```

Needs the decision-point dataset. Held-out seasons are never loaded. Results are in [docs/baselines-2023.md](docs/baselines-2023.md).

## Outcome model

```powershell
uv run pull-timing-outcome           # fit on 2015 to 2022, score on 2023
uv run pull-timing-outcome --trial   # test handedness and bullpen state
uv run pull-timing-hooks             # check the average-manager model, shows no team
```

Needs the decision points and reliever ratings. Held-out seasons are never loaded. Results are in [docs/outcome-model-2023.md](docs/outcome-model-2023.md).

## Planted-effect test

`uv run pull-timing-planted --cost 0.02 --cap 6` simulates leagues where teams have known pull-timing habits and checks that the pipeline finds them. Both settings are required on purpose. Comparing exits with the average manager finds them. Runs lost to timing is only a rough guide. See [docs/planted-effects.md](docs/planted-effects.md).

## Gate 1 and the league report

```powershell
uv run pull-timing-gate              # rehearse on 2023
uv run pull-timing-gate --run-once   # score 2024 and 2025, once only
uv run pull-timing-report --rehearse # test the report on made-up exits
uv run pull-timing-report            # every team, refused until Gate 1 has run
```

The rules are in [docs/freeze.md](docs/freeze.md). Results are saved in `results` inside the data folder.

## Leverage study

```powershell
uv run pull-timing-feasibility        # how small a gap could the data reveal? Shows no real result
uv run pull-timing-leverage --planted # check the pipeline finds gaps planted in made-up results
uv run pull-timing-leverage           # run the study and save every table
uv run python scripts/leverage_study.py  # rebuild the results, publish the tables and draw the charts
```

The findings are in [RESULTS.md](docs/leverage-study/RESULTS.md). This is a separate exploratory study: the rules are in [PREREG.md](docs/leverage-study/PREREG.md) and the range-width check is in [FEASIBILITY.md](docs/leverage-study/FEASIBILITY.md).

## Checking pitch counts

`uv run pull-timing-reconcile 2017` compares every pitcher's pitch count and batters faced between Savant and Retrosheet. It uses the same counts as the decision points and works for any season with Savant data (2017, 2023 and 2026 so far).

## Data notice

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
