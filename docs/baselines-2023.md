# Baselines, scored on 2023

**Date:** 2026-12-22. Fitted on 2015 to 2022, scored on 2023 (62,900 decision points). 2024 and later were not loaded.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## What is predicted
The starter's wOBA over the next three scheduled hitters, or to the end of the half-inning. If he is pulled partway through, the batters he did face still count.

All four baselines know the starter's talent, each hitter's talent, the lineup slot and whether a pitcher is batting. Three add one thing:

| Baseline | Effect added (wOBA points) | Error | Improvement over talent only | Calibration slope |
| --- | --- | --- | --- | --- |
| Talent only | | 237.81 | | 0.82 ± 0.15 |
| 100 pitches | -14.4 ± 9.7 | 237.81 | -0.00 ± 0.02 | 0.82 ± 0.15 |
| **Third time through** | **+6.4 ± 3.1** | **237.69** | **0.12 ± 0.06** | **0.86 ± 0.15** |
| Manager (pitch count and lead) | 1.2 ± 0.9 per unit of score | 237.73 | 0.08 ± 0.04 | 0.85 ± 0.15 |

± is a 95% margin, clustered by pitcher. Error is squared wOBA error per batter, times 1,000. Lower is better.

## Reading it
- **Third time through is the baseline to beat.** Its gain is clear but tiny, because three batters are mostly luck.
- **The 100-pitch effect points the wrong way.** Starters past 100 pitches do better than expected, most likely because only those pitching well are left in. It is not evidence that high pitch counts help.
- **Predictions are too spread out for 2023.** A slope of 0.86 is below the 0.9 to 1.1 pass mark, though the margin includes it. One season measures the slope only to about ±0.15.
- **The manager model ranks pulls well** (AUC 0.89), but picks right 93.5% of the time against 93.3% for always guessing "stay". High accuracy alone says little here.
- Keeping the flagged starts (openers, likely injuries) gives the same order, with a third-time effect of 4.7.

## Choices made
- **Lineup slot is in every baseline.** Without it the third-time effect was 8.7, inflated because that stretch begins with the best hitters.
- **Pitchers at bat are rated against other pitchers.** This is for the older seasons and did not improve 2023.
- Talent settings were chosen on 2016 to 2022. Park, home or road, and handedness are not included yet. If the model gains from park or home field, add them to the baselines too, so it is not credited for that.
