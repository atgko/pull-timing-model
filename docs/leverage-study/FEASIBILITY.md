# Range-width check: can this say anything about the Jays?

**Date:** 2026-12-24. Uses counts of batters and made-up results only. No bullpen result was looked at. The rules are in [PREREG.md](PREREG.md).

**No, not about the Jays alone.** Two seasons can reliably reveal only a gap of about 49 wOBA points between big and small moments. The agreed limit was 30, so the stop rule applies: **the league is the finding, and the Jays appear as one dot with a range.**

## How wide the range is
| Jays relievers, regular season | Batters | Low leverage | High leverage | Very high | Range | Detectable gap |
| --- | --- | --- | --- | --- | --- | --- |
| **2025 and 2026** | 4,928 | 2,795 | 1,263 | 845 | ±34 | **49** |
| 2025 | 2,387 | 1,357 | 600 | 401 | ±48 | 70 |
| 2026 | 2,541 | 1,438 | 663 | 444 | ±46 | 68 |
| 2025 and 2026, with starters in relief | 5,303 | 3,056 | 1,306 | 868 | ±33 | 48 |

Range and gap are in wOBA points (0.001). "Detectable" means found 80% of the time. Medium-leverage batters make up the rest.

- **A real 30-point problem would be missed more often than found.** The test catches it 41% of the time, and a 20-point problem 21% of the time.
- **More seasons are what it takes.** Reaching 30 points needs roughly 2.7 times as many batters, or more than five seasons of the same bullpen.
- **The Jays were used normally.** 25.6% of their relief batters came in high leverage, against 25.5% for the other teams.

## Does the method work?
Yes. Known gaps were planted in the real Jays schedule, 1,000 made-up histories for each size.

| Planted gap | Average found | Flagged | Range held the truth |
| --- | --- | --- | --- |
| 0 | 1 | 5% | 96% |
| 20 | 20 | 21% | 96% |
| 30 | 30 | 41% | 96% |
| 50 | 51 | 82% | 95% |
| 80 | 80 | 100% | 94% |

It finds the right size on average, raises false alarms 5% of the time, and its ranges are honest. This tests the statistics on made-up results. The full pipeline, with real ratings and expected wOBA, gets its own planted test in Phase 2.

**Two assumptions:** relievers sit about 20 points from their ratings, and vary about 30 points from day to day. They barely matter. With luck alone the detectable gap is still about 47.

## October
| Jays, October 2025 | Batters | High leverage |
| --- | --- | --- |
| Relievers | 290 | 83 |
| With starters in relief | 343 | 97 |

- Winning 8 of 12 games with a lead fits a true rate anywhere from 35% to 90%.
- Four of eight losses beginning with a lead fits anywhere from 16% to 84%.

The league benchmark can say whether those numbers are common. It cannot say whether this bullpen was good or bad in October.

## What can still be concluded
| Question | Possible? |
| --- | --- |
| Do relievers as a group do worse in big moments than expected? | Yes. Hundreds of thousands of batters |
| How far apart are teams, and does it repeat? | Yes |
| Is losing leads in October unusual? | Yes, league-wide |
| Did champions bring better late-inning bullpens? | Only if the edge was large. There are 11 champions |
| Did the Jays have a big-moment problem? | **No, in either direction** |

If the Jays look normal, the wording is "no evidence of a Jays-specific problem, and a gap under about 49 points cannot be ruled out". If they look bad, the same limit applies.

## Leverage check
The win chances behind leverage were compared with real results, league-wide, 2015 to 2024. They were within 4 points in every tenth of the scale. They are slightly too cautious at both ends: favourites win a little more often than the table says. That fits its assumption of two equal teams with no home advantage.

To rerun: `uv run pull-timing-feasibility`. Tables are `results/leverage/feasibility_*.csv` in the data folder.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
