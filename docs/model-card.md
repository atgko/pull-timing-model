# Model card (draft)

**Date:** 2026-12-23. **Status: not validated.** Gate 1 has not been run and no real pull timing has been calculated, for any team or for the league.

## What it does
At each moment a manager could have pulled his starter, it estimates how many runs a pull would have saved over the next three batters. From that it finds the point where the numbers first favoured the bullpen, and counts how many batters earlier or later the real pull came.

Teams are compared with the league average. It reports what the numbers favoured. It does not say a manager was wrong.

## Data
- **Retrosheet**, regular seasons. Fitted on 2015 to 2022 and tuned on 2023. 2024 and 2025 are held out. 2014 is used only for early ratings.
- **Baseball Savant**, 2017, 2023 and 2026, for data checks and the velocity test. Nothing from Savant is in the model.
- **Left out:** openers, bullpen days, likely injuries, ejections, suspended games, extra innings and the postseason.

## What goes in
| Part | Inputs |
| --- | --- |
| Starter | Strikeout, walk, home run and other-hit ratings; pitch count; third time through |
| Hitters | The same four ratings for the next three scheduled hitters; lineup slot |
| Matchup | Hands, plus each player's own platoon split, pulled hard toward average |
| Setting | Park, home or road, league level so far that season |
| Reliever | The average rested reliever, rated the same way, weighted by how many are left- or right-handed |

Ratings use earlier dates only. **Tested and dropped:** velocity lost, bullpen state, and a boosted model.

## How well it does so far
- **Starters, 2023:** better than all four baselines, but the gain over "third time through" just misses being clear of zero (0.27 ± 0.28). Calibration slope 0.81 ± 0.12, short of the 0.9 target.
- **Starters, four earlier seasons:** gain 0.37 ± 0.15, slope 0.96 ± 0.05. Some settings were tuned on those years.
- **Relievers, five seasons from 2018 to 2023:** slopes 0.87 to 0.98, each ± 0.15 to 0.18. Average error 0 to 4 wOBA points, in the direction of making relievers look slightly worse than they were.

Details: [outcome-model-2023.md](outcome-model-2023.md).

## What it cannot see
- Injuries, soreness, warmups in the bullpen, or the manager's plan.
- How sharp a starter is that day, which varies by about 33 wOBA points ([form.md](form.md)).
- Who is unavailable for reasons other than recent use. About 11% of relievers used were not in the model's pool.

## Known weak points
- **Starters left in are usually pitching well.** That hides how much the average starter would fade, and flatters staying in.
- **The model sees almost no harm in a high pitch count,** most likely for the same reason. Projections past the exit inherit this.
- **The planted-effect test passed only in part.** Teams compared with the league come out about right unless every team reads a starter's hidden form strongly. The model calls the league as a whole too early, so no claim is made about managers as a group. See [planted-effects.md](planted-effects.md).
- **One team-season is uncertain by about ±1.9 batters.** Differences smaller than that are close calls.
- **The third batter in a window is less certain to come up.** This is handled with an average chance by number of outs.

## Notices
The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org". Pitch tracking data: Baseball Savant. This is an independent analysis, not an official MLB product.
