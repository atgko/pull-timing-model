# Does the velocity effect hold up on 2023?

**Date:** 2026-12-22. **Result:** not confirmed. The 2017 test was rerun on 2023 with only the year changed.

Points of expected wOBA for each 1 mph lost, with 95% intervals:

| | 2017 (where it was found) | 2023 (fresh season) |
| --- | --- | --- |
| Effect | 11.0 (4.5 to 17.4) | 3.2 (-4.8 to 11.2) |
| April to June | 9.5 | 1.6 |
| July on | 12.1 | 4.4 |
| Gain on unseen halves, velocity only | 35.7 ± 41.6 | -2.2 ± 17.2 |
| Gain on unseen halves, all six signals | -27.2 ± 65.3 | -36.0 ± 42.3 |
| Plate appearances | 46,656 | 38,952 |

Rerunning 2017 gave the numbers in [fatigue-2017.md](fatigue-2017.md), so the code has not drifted.

## Reading it
- **The direction repeats, the size does not.** 2023 is consistent with no effect and, just about, with the 2017 one. The gap between the seasons (7.8 points, standard error 5.3) could be chance.
- **It does not help predictions on 2023.** That is the test that decides whether it goes in the model.
- **Expect less than 11.** 2017 was picked out because it looked strong, so its estimate probably runs high.
- **Average fade looks the same in both years:** about 0.2 to 0.3 mph down by pitches 61 to 90.

## Data check
Every pitching appearance now matches between Savant and Retrosheet. The Retrosheet side uses the same counts as the decision points.

| Season | Games | Appearances matched | Same pitch count | Same batters faced |
| --- | --- | --- | --- | --- |
| 2017 | 2,430 | 20,516 of 20,516 | 99.37% | 99.79% |
| 2023 | 2,430 | 20,629 of 20,629 | 99.49% | 99.93% |
| 2026 | 2,429 | 20,800 of 20,800 | 99.66% | 99.90% |

No count is off by more than 6 pitches. The largest gaps come from at-bats split between two pitchers. Pitch speed is missing for 0.4% of 2017 pitches and under 0.1% in 2023 and 2026. For 2026 only these checks were run: no results, for the Blue Jays or anyone else.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org". Pitch tracking data: Baseball Savant.
