# Model card

**Date:** 2026-12-23. **Status: Gate 1 missed on calibration.** The model beat every pull rule on 2024 and 2025, but its slope was 0.82 ± 0.10 against a target of 0.9 to 1.1 ([gate-1.md](gate-1.md)). Runs lost to timing should be read with that in mind. Exits against the average manager do not depend on it. Results: [results-2026.md](results-2026.md).

## What it does
It answers two questions, always as a team against the league average.

1. **Who pulls earlier or later than the average manager?** At each decision point it compares the manager's choice with what managers as a group did in similar spots that season. The result is in batters. It says who is different, not who is right.
2. **What did the timing cost?** It estimates how many runs a pull would have saved over the next three batters, and adds up the edge for each batter faced on the wrong side of it. This is expected runs, not runs that scored.

It reports what the numbers favoured. It does not say a manager was wrong.

## Data
- **Retrosheet**, regular seasons. Fitted on 2015 to 2022 and tuned on 2023. 2024 and 2025 were held out for Gate 1. 2014 is used only for early ratings.
- **Baseball Savant**, 2017, 2023 and 2026, for data checks and the velocity test. Nothing from Savant is in the model.
- **Left out:** openers, bullpen days, likely injuries, ejections, suspended games, extra innings and the postseason. Late no-hit bids are listed on their own.

## What goes in
| Part | Inputs |
| --- | --- |
| Starter | Strikeout, walk, home run and other-hit ratings; pitch count; third time through |
| Hitters | The same four ratings for the next three scheduled hitters; lineup slot |
| Matchup | Hands, plus each player's own platoon split, pulled hard toward average |
| Day so far | His results that day against what was expected, pulled hard toward average |
| Setting | Park, home or road, league level so far that season |
| Reliever | The average rested reliever, rated the same way, weighted by how many are left- or right-handed |

Ratings use earlier dates only. **Tested and dropped:** velocity lost, bullpen state, and a boosted model.

## How well it does so far
- **Starters, 2024 and 2025 (never seen before):** better than every baseline, by 0.31 ± 0.21 over "third time through". Slope 0.82 ± 0.10, so predictions are spread too wide.
- **Starters, 2023:** better than all four baselines, but only just over "third time through" (0.35 ± 0.31). The day so far was added after a near miss on this season, so it is not a clean test. Calibration slope 0.81 ± 0.12, short of the 0.9 target.
- **Starters, four earlier seasons, before the day so far was added:** gain 0.37 ± 0.15, slope 0.96 ± 0.05. Some settings were tuned on those years.
- **Relievers, five seasons from 2018 to 2023:** slopes 0.87 to 0.98, each ± 0.15 to 0.18. Average error 0 to 4 wOBA points, in the direction of making relievers look slightly worse than they were.

Details: [outcome-model-2023.md](outcome-model-2023.md).

## What it cannot see
- Injuries, soreness, warmups in the bullpen, or the manager's plan.
- How sharp a starter is that day, which varies by about 33 wOBA points ([form.md](form.md)).
- Who is unavailable for reasons other than recent use. About 11% of relievers used were not in the model's pool.

## Known weak points
- **Starters left in are usually pitching well.** That hides how much the average starter would fade, and flatters staying in.
- **The model sees almost no harm in a high pitch count,** most likely for the same reason. Projections past the exit inherit this.
- **One season rarely settles a team's habit.** The range is about ±1.1 to 1.2 batters. In simulations, a habit that moved exits by 0.6 batters stood out in 1 team-season in 4, but in 70 to 85% of teams over eight seasons.
- **Those ranges are slightly narrow.** They held the truth 91 to 92% of the time in new simulations, not 95%.
- **Runs lost to timing runs high,** because noise can only add to it. Only differences between teams are usable, and most are smaller than the range.
- **No claim is made about managers as a group.** The model called the whole league too early in every simulation. See [planted-effects.md](planted-effects.md).
- **Starter ratings matter most.** Without them, 19% of team-season calls change. If the ratings miss something about a rotation, its manager gets the credit or the blame. No setting we tried turned an early team into a late one ([sensitivity.md](sensitivity.md)).
- **The third batter in a window is less certain to come up.** This is handled with an average chance by number of outs.

## Notices
The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org". Pitch tracking data: Baseball Savant. This is an independent analysis, not an official MLB product.
