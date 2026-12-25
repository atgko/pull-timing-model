# Results: who has a quick hook?

**Date:** 2026-12-23. Every team against the average manager, 2015 to 2026. The rules were fixed first in [freeze.md](freeze.md). Gate 1 was missed on calibration ([gate-1.md](gate-1.md)), which affects runs lost but not the exits below.

![League chart](images/league-chart.png)

## Some teams really do differ
**Nine of 30 teams fall outside the league average over 2015 to 2025.** With team labels shuffled 100 times, about 1.4 stood out on average and never more than 5.

| Team | Batters per start against the average manager |
| --- | --- |
| Rays | -1.09 ± 0.47 |
| Dodgers | -0.89 ± 0.31 |
| Twins | -0.50 ± 0.45 |
| Tigers | -0.43 ± 0.42 (close call) |
| Astros | +0.38 ± 0.32 |
| Braves | +0.39 ± 0.18 |
| Rockies | +0.41 ± 0.25 |
| Nationals | +0.59 ± 0.41 |
| White Sox | +0.67 ± 0.36 |

- **It repeats.** Teams' figures for 2015 to 2019 and 2020 to 2025 have a correlation of 0.58. Within a season, alternate games have a correlation of 0.70. Some of that is the same rotation and front office, not only the manager.
- **The differences are small.** Even the Rays are about one batter a start from average.
- **"Close call" was defined after seeing the numbers.** The freeze said teams just outside their range are close but gave no cutoff. The Tigers clear theirs by 0.01. The next closest, the Twins, clear theirs by 0.05.

## Blue Jays: average
| Seasons | Batters per start |
| --- | --- |
| 2015 to 2025 | -0.03 ± 0.40 |
| 2025 | +0.17 ± 1.03 |
| 2026 | -0.10 ± 0.85 |

Two single seasons stood out: 2019 (-1.4 ± 0.5, quicker) and 2023 (+0.8 ± 0.8, longer, and only just). With 12 seasons checked, one could be chance.

**No-hit bids in 2026,** left out of the averages. These are starts still unhit in the 7th:

| Start | At the exit | Against the average manager |
| --- | --- | --- |
| Cease, July 8 at San Francisco | 8 no-hit innings and a 10-0 lead. Sent out for the 9th at 115 pitches, gave up a single, out at 118 | About 5 batters longer |
| Cease, August 22 at New York | Lost it with two outs in the 7th, out at 111 | About 3 longer |
| Soriano, September 14 at home | Lost it in the 7th, out at 90 after 5 hits | About average |

Single starts are stories, not evidence.

## Runs lost to timing: no ranking
The model missed its calibration mark, and this number runs high by design. League-wide levels are not published. Only the Rockies, Brewers, Rays, Twins and Tigers fell outside their range over 2015 to 2025, and we make no claim from it.

## What happened to the leads
The exits above say when starters came out, not how the game went. This count was added after the freeze to answer that question. It is exploratory, and it uses leads lost (tied or behind at any later point), not official blown saves.

| Starter left with a lead | Times | Lead later lost | Game lost |
| --- | --- | --- | --- |
| League, 2015 to 2025 | 21,374 | 25.1% | 15.8% |
| Blue Jays, 2015 to 2025 | 722 | 23.4% | 15.0% |
| League, 2026 | 2,023 | 26.1% | 17.0% |
| Blue Jays, 2026 | 49 | 14.3% (7) | 12.2% (6) |

- **More leads are lost after the starter leaves.** From the 5th inning on, 5,093 were lost after an exit and 4,111 with the starter still in (2015 to 2025).
- **In similar spots, staying in was no safer.** Pulls were matched to moments where the starter stayed in, by inning, lead, outs, runners, home or away, pitch count range and runs allowed (innings 5 to 8, leads of 1 to 4, 2015 to 2026). The lead was lost 32.6% of the time either way (difference 0.0 ± 1.2 points). The game was lost 20.6% against 20.1% (difference 0.5 ± 1.0).
- **Quick-hook teams do not clearly lose more or fewer leads.** The correlation across 30 teams is 0.12.
- **This does not show the pulls were right.** Managers leave in the pitchers they trust, and the match does not include pitcher or bullpen quality.

Scripts: `exploratory/blown_leads.py` and `blown_leads_read.py` in the data folder.

## The rest of the inning after the exit
Also exploratory and added after the freeze. Runs charged to each starter match the official pitching lines in every start, 2015 to 2026.

| After the starter left | Blue Jays, 2015 to 2025 | League, 2015 to 2025 | Blue Jays, 2026 |
| --- | --- | --- | --- |
| Exits with runners on | 562 of 1,547 | 16,448 of 46,763 | 50 of 131 |
| Starter was then charged an earned run | 180 (32%) | 34% | 12 (24%) |
| Earned runs added to starters | 236 | 7,870 | 19 |
| Runners left on who scored | 30% (265 of 875) | 33% | 27% (22 of 81) |
| Runner in scoring position: no more runs that inning | 59% (228 of 388) | 56% | 67% (22 of 33) |
| Reliever started a fresh inning: 1-2-3 | 34% (295 of 878) | 33% | 32% (22 of 68) |
| Reliever started a fresh inning: scoreless | 73% (642 of 878) | 74% | 91% (62 of 68) |

- **The Jays are close to the league.** With their mix of runners and outs, an average team would escape 57% of the jams. The Jays' 59% has a range of 54 to 64%.
- **Similar spots where the starter stayed in went about the same,** league-wide, innings 5 to 8, 2015 to 2026. Jams escaped: 56.4% pulled, 57.4% stayed (difference -1.0 ± 1.3 points). 1-2-3 innings: 33.0% and 32.9% (0.1 ± 1.2). Scoreless innings: 74.2% and 72.8% (1.4 ± 1.2), a small edge for the fresh reliever.
- **The same limit applies.** The match does not include pitcher or bullpen quality.

Scripts: `exploratory/after_exit.py` and `after_exit_read.py` in the data folder.

## What this does not show
- **Who is right.** A quick hook can be a good plan.
- **Why.** Front offices, pitch limits and rotations all shape exits. A team whose starters our ratings misjudge would also look different.
- **Exact ranges.** In simulations they held the truth 87 to 90% of the time over many seasons, not 95%.

## Still to do
- Show the Blue Jays with and without the hand-checked injury exits and close calls.
- Two sensitivity checks: the reliever actually used, and how hard ratings are pulled toward average.

To rerun: `uv run pull-timing-report`, then `uv run python scripts/league_chart.py`. The shuffle test is `exploratory/check_league.py` in the data folder.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
