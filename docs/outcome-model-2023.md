# Outcome model, scored on 2023

**Date:** 2026-12-23. Fitted on 2015 to 2022, scored on 62,167 decision points from 2023. 2024 and 2025 were not loaded. The rules were written first, in [outcome-model-plan.md](outcome-model-plan.md).

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## Result: better than every baseline on 2023, but calibration is short

Improvement in squared wOBA error per window, times 1,000. ± is a 95% margin, clustered by pitcher. Every baseline includes park and home or road. The model includes the starter's day so far, added 2026-12-23.

| Baseline | Model's gain on 2023 | Before the day so far |
| --- | --- | --- |
| Talent only | 0.47 ± 0.32 | 0.38 ± 0.29 |
| 100 pitches | 0.47 ± 0.32 | 0.39 ± 0.29 |
| **Third time through** | **0.35 ± 0.31** | **0.27 ± 0.28** |
| Manager (pitch count and lead) | 0.38 ± 0.31 | 0.30 ± 0.28 |

The day so far was tried after the near miss was known, so 2023 is no longer a clean test. Only 2024 and 2025 are.

**Calibration is also short on 2023:** the slope is 0.81 ± 0.12, against a target of 0.9 to 1.1. The predictions are too spread out. The third-time baseline has the same problem that year (0.84).

### Is that the model or the season?

This table was made before the day so far was added. With it, the slopes barely change (see below).

**Update after Gate 1:** the slope was 0.82 in both 2024 and 2025, so it was not just the season. The answer below was wrong.

Mostly the season, on this evidence. Each earlier season below was predicted using only the seasons before it:

| Season | Gain over third time through | Model's slope | Baseline's slope |
| --- | --- | --- | --- |
| 2018 | 0.19 ± 0.26 | 0.88 ± 0.09 | 0.93 |
| 2019 | 0.30 ± 0.28 | 0.95 ± 0.10 | 0.98 |
| 2021 | 0.65 ± 0.38 | 1.02 ± 0.11 | 0.80 |
| 2022 | 0.35 ± 0.28 | 1.00 ± 0.13 | 1.05 |
| **All four** | **0.37 ± 0.15** | **0.96 ± 0.05** | **0.92** |
| 2023 | 0.27 ± 0.28 | 0.81 ± 0.12 | 0.85 |

These four seasons are not a clean test: the talent settings were tuned on 2016 to 2022. No single part of the model explains 2023, so nothing was adjusted to fix it.

**For Gate 1:** a single season often cannot separate the model from the third-time baseline. 2024 and 2025 together should give a margin of about ±0.2 on the gain and ±0.09 on the slope.

### Predicted and actual on 2023

| Tenth | Predicted wOBA | Actual wOBA |
| --- | --- | --- |
| Lowest | .265 | .263 |
| 2 | .286 | .295 |
| 3 | .298 | .309 |
| 4 | .308 | .305 |
| 5 | .316 | .321 |
| 6 | .324 | .318 |
| 7 | .333 | .337 |
| 8 | .342 | .334 |
| 9 | .355 | .350 |
| Highest | .378 | .362 |

Ejected starts and bullpen days were removed after the first scoring, which moved no gain by more than 0.05. The tests of handedness, bullpen state, velocity and boosting were run before bullpen days came out.

The order is right overall, with small slips in the middle. The miss is mostly in the toughest spots, where starters did better than predicted. That matters here, because those are the spots where the model would favour a pull.

## What stayed and what went

Gain in log loss, thousandths per batter, against the same model without the block:

| Block | 2018, 2019, 2021, 2022 | 2023 | Decision |
| --- | --- | --- | --- |
| Handedness | +0.93 ± 0.23 | +0.79 ± 0.47 | **Keep** |
| Bullpen state | -0.04 ± 0.05 | -0.05 ± 0.05 | **Drop** |
| Velocity (fitted on 2017) | not tested | -0.10 ± 0.13 | **Drop** |

- **Handedness helped in every season.** Individual platoon splits need heavy shrinkage: about 2,500 batters faced for pitchers and 5,000 plate appearances for hitters, tuned on 2016 to 2022. That is harder than the PRD's unconfirmed starting points.
- **Bullpen state** does not help predict the starter. The bullpen still decides what he is compared with.
- **Velocity:** 11 points per mph in 2017 again, but it did not carry over to 2023. See [velocity-2023.md](velocity-2023.md).

## Added: the day so far

Adds one input: how the starter's results that day compare with what was expected of him, pulled hard toward zero. The rule was written before fitting. Athavan approved it on 2026-12-23, and the PRD now says so.

| Season | Gain in log loss | Gain over third time through | Slope |
| --- | --- | --- | --- |
| 2018 | +0.14 ± 0.16 | 0.30 ± 0.30 | 0.88 |
| 2019 | +0.27 ± 0.19 | 0.51 ± 0.32 | 0.96 |
| 2021 | -0.04 ± 0.17 | 0.61 ± 0.40 | 0.98 |
| 2022 | +0.04 ± 0.16 | 0.44 ± 0.32 | 0.99 |
| **All four** | **+0.11 ± 0.09** | | |
| **2023** | **+0.08 ± 0.16** | **0.35 ± 0.31** | **0.81** |

- **It passes the keep rule,** and with it the model clears every baseline on 2023. The slope is still short of 0.9.
- **It does not fix the form problem** in [planted-effects.md](planted-effects.md).

## Does the simple model leave accuracy behind?

No. A boosted model with the same inputs did worse on 2023: log loss was 0.77 ± 0.53 thousandths higher and wOBA error 0.15 ± 0.16 higher. The number of trees was chosen on 2022.
