# Results: was the bullpen fine until it mattered?

**Date:** 2026-12-24. The rules were written first in [PREREG.md](PREREG.md). This side study came after the pull-timing model was frozen, so all of it is exploratory.

## In plain language
Relievers across MLB do about as well as expected in big moments. We found no evidence that the Blue Jays bullpen fell apart in them during 2025 and 2026, but two seasons are too few to rule out a modest problem. In October 2025 the Jays won 8 of the 12 games they led when the starter left, when about 8.6 wins were expected. Four of their eight losses still came from ahead, which no other postseason team since 2015 has matched, partly because few teams led that often. Title teams did not arrive with better big-moment bullpens than other playoff teams.

## The ranges
One wOBA point is 0.001. Gaps are big moments minus small ones, so positive means worse when it mattered.

| Question | Result | 95% range | Source |
| --- | --- | --- | --- |
| League gap, 2015 to 2025 | -1 | -3 to +2 | `bands` |
| **Jays gap against other teams, 2025 and 2026 (primary test)** | **-11** | **-43 to +23** | `jays` |
| Jays, 2025 | -26 | -79 to +25 | `jays` |
| Jays, 2026 | +3 | -41 to +48 | `jays` |
| Jays October wins from ahead, against expected | 0.94 times | 0.56 to 1.31 times | `october_jays` |
| Champions against other playoff teams, going in | 13 worse | Chance alone: 15 better to 15 worse | `champions_test` |

Sources are CSV files in [tables](tables).

## What this cannot show
- **That nothing was wrong with the Jays.** The smallest gap we could reliably detect is about 49 points. The agreed limit was 30, so there is no Jays-specific conclusion in either direction ([FEASIBILITY.md](FEASIBILITY.md)).
- **Whether the October bullpen was good or bad.** It was 18 games.
- **Who was right or wrong,** or why a pitcher was chosen.
- **What makes a champion.** With 11 of them, only a large edge would show.

## Big moments
![Leverage curve](../images/leverage-curve.png)

- **The league line stays near zero.** No step of the curve is more than 4 points from expected.
- **2026 agrees.** Its gap is also about zero, with a wider range of ±8.
- **The Jays dot sits below zero,** which means better than expected, but its range reaches zero.

![Teams by moment](../images/teams-by-moment.png)

- **Most of the spread is what chance would give.** Over 2015 to 2025, chance accounts for about 87% of it (`spread`).
- **It does not repeat.** A team's gap in odd games barely matches its even games (correlation 0.07), or its next season (-0.05) (`repeats`).
- **The Jays rank 23rd of 30,** where 1st is the largest drop-off in big moments (`teams_2025_2026`).

## October
**The Jays won 8 of the 12 games they led when the starter left. About 8.6 wins were expected.** That allows for the score, inning, runners, hitters and relievers used. Without the relievers-used control, 9.2 were expected. Either way, it is an ordinary result (`october_jays`).

![October leads](../images/october-leads.png)

Of the 90 postseason teams that led at least once when the starter left, 23 fell further short of expected wins than the Jays did (`october_won`).

**Four of the eight losses began with a lead.** For other postseason teams it was 17% (74 of 432). No other team since 2015 had four (`october_ahead`).

**That share depends on how often a team led, so it is the weaker number.** A team that rarely leads has few chances to lose from ahead.

| When the starter left | Jays, 2025 | Other postseason teams |
| --- | --- | --- |
| Led | 12 of 18 games (67%) | 380 of 862 (44%) |
| Lost after leading | 4 of 12 (33%) | 74 of 380 (19%) |

(`october_led`)

**Relievers lost more leads than expected: 6 against 2.3.** This looks unusual alone (p-value 0.045), but not after correcting for ten comparisons (0.45). With starters in relief included, it is 6 against 3.3. A lost lead is not always a lost game: the Jays won one of the five games in which it happened.

### The four losses
| Game | Lead when the starter left | How it got away |
| --- | --- | --- |
| Oct 7, at Yankees | 3 | Judge tied it with a homer off Varland in the 4th. Chisholm put the Yankees ahead with a homer off Varland in the 5th |
| Oct 17, at Mariners | 1 | Raleigh tied it with a homer off Little in the 8th. Suarez hit a grand slam off Domínguez later that inning |
| Oct 27, at Dodgers | 2 | Freeman won it with a homer off Little in the 18th. The Dodgers had tied it in the 5th off Fluharty and in the 7th off Domínguez |
| Nov 1, Game 7 vs. Dodgers | 2 | Rojas tied it with a homer off Hoffman in the 9th, two outs from the title. Smith won it with a homer off Bieber in the 11th |

**Little appears in two of the four.** He gave up the tying homer on October 17 and the winning homer on October 27. That is a fact about two plate appearances, not evidence about him: the second came in the 18th inning of a tied game, and five other pitchers also gave up a tying or go-ahead run in these games (`turning_points`).

## Champions
Compared with the other playoff teams of the same year, the 11 title teams were 13 points worse in big moments during the regular season. Chance alone gives up to 15 either way. Only 3 of 11 were better (`champions`).

This does not mean champions were lucky. It means this measure does not separate them from other playoff teams.

## Every comparison
| Test | P-value | After correction |
| --- | --- | --- |
| **Jays gap, 2025 and 2026 (primary)** | 0.52 | Not needed |
| Jays, 2025 | 0.32 | 1.00 |
| Jays, 2026 | 0.90 | 1.00 |
| Better relievers | 0.60 | 1.00 |
| Middle relievers | 0.54 | 1.00 |
| Worse relievers | 0.85 | 1.00 |
| October leads lost per batter | 0.045 | 0.45 |
| October wins from ahead | 0.97 | 1.00 |
| October losses from ahead | 0.07 | 0.54 |
| Champions, going in | 0.08 | 0.55 |
| Team gaps beyond chance | 0.05 | 0.49 |

None stands out after correction (`tests`). With starters in relief the Jays gap is also -11, and at very high leverage it is 0.

## Why to trust the method
- **It finds gaps that are there.** Planted gaps of 0, 25 and 50 points in made-up results came back as 0, 26 and 51 (`planted`).
- **Expected matches actual.** Across ten groups of batters, expected and real wOBA differ by less than 6 points (`calibration`).
- **The October counts were checked twice,** the second time directly from the raw plays.

**Weak points:** the October questions were noticed before they were tested, and the main October version was named only after the results ([deviations](PREREG.md#deviations)).

## Is it publishable?
**Yes, under the gate agreed before the results.** "Normal" was the expected answer, and Athavan agreed to publish it. Safe wording:

- "Relievers hold up in big moments."
- "I found no evidence that the Jays bullpen fell apart in big moments, though a modest problem could still hide in two seasons."
- "The Jays won 8 of 12 October games they led when the starter left. About 8.6 were expected."

Avoid "the bullpen was fine", "the Jays were unlucky", and the four-of-eight figure without how often they led. Every published figure needs the notice below.

To rebuild the results and charts: `uv run python scripts/leverage_study.py`. It copies the saved tables from the two checks on made-up data. To rerun those first: `uv run pull-timing-feasibility` and `uv run pull-timing-leverage --planted`.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
