# Planted-effect test: can the pipeline find habits we planted?

**Date:** 2026-12-23. **Result: not passed for batters early or late.** That measure barely picks up the habits that were planted. Runs and a comparison with the average manager do better. Settings: bullpen cost 0.02 runs, up to 6 batters past the exit.

## Correction: which measure finds the habits?

The table further down compares the pipeline's figure with the figure a perfect model would give. That is not the same as finding the habit. A direct check, on one new draw of three leagues, gave this for single team-seasons:

| Measure, against the league | Match with a perfect model | Match with the planted habit |
| --- | --- | --- |
| Batters early or late against the model | 0.74 to 0.89 | **0.06 to 0.10** |
| Runs lost to timing | 0.69 to 0.94 | 0.27 to 0.37 |
| **Exit against the average manager's** | not applicable | **0.51 to 0.58** |

- **Batters early or late mostly reflects the roster,** not the manager. The most likely reason is that in many starts the model wants him out at once or never, so pulling a batter sooner or later doesn't change the count.
- **Exit against the average manager** asks when he left compared with similar starters in similar spots. It does not use the outcome model, so hidden form did not hurt it. Over eight seasons the match rises to 0.73 to 0.79. It says who is early or late, not who is right.
- **The stakes are small.** Timing cost about 0.04 runs a start in these leagues, or 6 to 7 runs a season. That rests on the model's flat view of fatigue.

Script: `exploratory/compare_measures.py` in the data folder.

## How it works
It uses 30,000 real starts, lineups and bullpens from 2015 to 2022, with simulated results. Ten teams pull 1.5 batters early, ten 1.5 late and ten on time. Starters have good and bad days of the size measured in [form.md](form.md), which the pipeline is never told about. It is then judged on what would be published: each team-season against the league average.

"Reads form" means pulling 1.5 batters (some) or 3 batters (strongly) sooner for each standard deviation of bad form, seen perfectly. That is an assumption. The data cannot tell us how much real managers see.

| Who reads form | Simulated leagues | Match with a perfect model (1 is best) | Size recovered | Typical miss, batters | Intervals that held the truth |
| --- | --- | --- | --- | --- | --- |
| Nobody | 2 | 0.82, 0.81 | 82%, 86% | 0.7, 0.7 | 99%, 97% |
| Half the teams, some | 1 | 0.81 | 89% | 0.7 | 97% |
| Every team, some | 1 | 0.72 | 74% | 0.9 | 96% |
| Half the teams, strongly | 2 | 0.88, 0.67 | 96%, 67% | 0.6, 0.9 | 98%, 90% |
| **Every team, strongly** | 2 | **0.59, 0.57** | **61%, 63%** | **1.1, 1.2** | **82%, 82%** |

These are for the current model. Adding the day so far changed almost nothing.

## Reading it
- **Teams that read form were not singled out.** Their error differed from other teams' by 0.2 batters at most.
- **League-wide claims are not safe.** The model called the whole league 0.8 to 3.0 batters too early in every run. Comparing with the league average removes most of this, as agreed.
- **Results swing between runs.** The same "half the teams, strongly" league gave a good match once and a mediocre one the next time. The value of pulling is nearly flat within a start, so small errors move the pull point a long way.
- **One team-season is very uncertain.** The interval is about ±1.9 batters, so even a real habit of 1.5 batters would often be a close call.
- **Real habits may be smaller than the ones planted here.** They would be harder to find.

## What changed since the first version
- **Intervals were rebuilt.** They now include differences between a team's own starters, so a pitcher rated wrongly all season counts once. They are centred on the estimate, because noise makes a first crossing come sooner. They aim to cover a team's lasting habit, so holding the truth more than 95% of the time here is expected.
- **The first version** compared league averages and found 3 of 5 habits. It is replaced by this one.

## To rerun
`uv run pull-timing-planted --cost 0.02 --cap 6` takes about 50 minutes and 1.5 GB of memory. Use `--seed` for a different draw.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
