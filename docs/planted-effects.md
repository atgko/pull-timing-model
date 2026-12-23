# Planted-effect test: can the pipeline find habits we planted?

**Date:** 2026-12-23. **Result: exits against the average manager find planted habits. Runs lost to timing are only a rough guide.** Settings: bullpen cost 0.02 runs, up to 6 batters past the exit.

## The three measures

Each cell gives the range over four simulated leagues from one new draw (seed 7), which played no part in building the measures. 1 is a perfect match.

| Measure, team against the league | Compared with | Match, one season | Match, eight seasons | 95% range, one season | Ranges that held the truth, one season |
| --- | --- | --- | --- | --- | --- |
| **Batters longer than the average manager** | The planted habit | **0.66 to 0.72** | **0.86 to 0.89** | ±1.1 to 1.2 batters | 91 to 92% |
| Runs lost to timing | A perfect model | 0.55 to 0.90 | 0.61 to 0.92 | ±0.04 to 0.06 runs a start | 86 to 88%, before model error |
| Batters late against the model (dropped) | The planted habit | 0.09 to 0.17 | 0.09 to 0.29 | ±2.0 to 2.3 batters | 78 to 85%, before model error |

The four leagues are: nobody sees the starter's form, half the teams see it strongly, every team sees some, every team sees it strongly.

## Batters longer than the average manager
- **It gets the size right.** Recovered differences were 1.03 to 1.10 times the planted ones.
- **Hidden form barely hurts it.** The match falls from 0.72 to 0.66 at worst.
- **One season rarely settles it.** The planted habits moved the real exit by about 0.6 batters on average. A habit that size was flagged in about 1 team-season in 4, and in 70 to 85% of teams over eight seasons. None was flagged in the wrong direction.
- **False alarms:** 7 to 11% of team-seasons with no habit were flagged, against a target of 5%. Over eight seasons there were none among ten teams.
- **Ranges are still a little narrow:** 91 to 92% held the truth in one season and 87 to 90% over eight, against a target of 95%. Treat a team just outside its range as a close call.

## Runs lost to timing
- **The level is too high.** Real losses were about 0.05 runs a start and the pipeline reported 0.08 to 0.14, because noise can only add to the total. Do not publish a league-wide figure from it.
- **Teams barely differ.** The true spread between teams was 0.02 runs a start, about 3 runs a season. With model error included, the range on one team-season is ±0.05 to 0.07 runs a start, or about ±8 to 12 runs, so most teams can't be told apart. Those ranges held the truth 90 to 91% of the time (two leagues, seed 2026).
- **It weakens if every team reads form strongly** (match 0.55).
- **It rests on the model's flat view of fatigue.** If starters really fade faster, timing costs more than this.

## How it works
It uses 30,000 real starts, lineups and bullpens from 2015 to 2022, with simulated results. Ten teams aim to pull 1.5 batters early, ten 1.5 late and ten on time. Many exits can't move that far, because the best moment is often right away or never. The truth is therefore the change each habit really made.

Starters have good and bad days of the size measured in [form.md](form.md). "Sees form" means pulling 1.5 batters (some) or 3 batters (strongly) sooner for each standard deviation of bad form. That is an assumption.

**Limit:** simulated managers do not react to score, runners or innings. The check below covers those on real starts.

## Does the average manager look like real managers?
Yes. Fitted on half of each season's games from 2015 to 2022 and scored on the other half:
- It beats pitch count and lead in every season (log loss 0.114 to 0.165, against 0.152 to 0.201).
- In the likeliest tenth of spots it expects a pull 47.7% of the time, and managers pulled 45.3%. The other tenths are within 1.2 points.
- It understates how long a starter lasts if he is left in at those likeliest spots (2.4 batters expected, 2.9 real).

No team or league pull timing was shown. Rerun with `uv run pull-timing-hooks` (about 90 seconds).

## What changed while testing
- **An earlier table was misleading.** It compared the pipeline with a perfect model and called that a match with the truth. For batters late, it did not show whether habits were found.
- **Bullpen detail was added to the average manager** after the first run, which held the truth only 78% of the time. The match rose from 0.60 to 0.69 on that draw. The table above uses a different draw.
- **Ranges now allow for few starters.** A team-season is worth only about seven equal starters.

## To rerun
`uv run pull-timing-planted --cost 0.02 --cap 6` needs about 2.5 GB of memory and roughly 30 minutes. `--draws 0` skips model error and takes about 10 minutes. Use `--seed` for a different draw.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
