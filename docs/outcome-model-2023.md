# Outcome model, scored on 2023

**Date:** 2026-12-22. Fitted on 2015 to 2022, scored on 62,863 decision points from 2023. 2024 and 2025 were not loaded. The rules were written first, in [outcome-model-plan.md](outcome-model-plan.md).

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

## Result: better than every baseline, but short of the pass mark on 2023 alone

Improvement in squared wOBA error per window, times 1,000. ± is a 95% margin, clustered by pitcher. Every baseline now includes park and home or road.

| Baseline | Model's gain on 2023 | Clear of zero? |
| --- | --- | --- |
| Talent only | 0.38 ± 0.29 | Yes |
| 100 pitches | 0.39 ± 0.29 | Yes |
| **Third time through** | **0.26 ± 0.28** | **No, just** |
| Manager (pitch count and lead) | 0.30 ± 0.28 | Yes, just |

**Calibration is also short on 2023:** the slope is 0.80 ± 0.12, against a target of 0.9 to 1.1. The predictions are too spread out. The third-time baseline has the same problem that year (0.84).

### Is that the model or the season?

Mostly the season, on this evidence. Each earlier season below was predicted using only the seasons before it:

| Season | Gain over third time through | Model's slope | Baseline's slope |
| --- | --- | --- | --- |
| 2018 | 0.21 ± 0.26 | 0.88 ± 0.09 | 0.93 |
| 2019 | 0.29 ± 0.28 | 0.95 ± 0.09 | 0.98 |
| 2021 | 0.68 ± 0.38 | 1.01 ± 0.11 | 0.79 |
| 2022 | 0.35 ± 0.27 | 0.99 ± 0.13 | 1.03 |
| **All four** | **0.38 ± 0.15** | **0.95 ± 0.05** | **0.91** |
| 2023 | 0.26 ± 0.28 | 0.80 ± 0.12 | 0.84 |

These four seasons are not a clean test: the talent settings were tuned on 2016 to 2022. No single part of the model explains 2023, so nothing was adjusted to fix it.

**For Gate 1:** a single season often cannot separate the model from the third-time baseline. 2024 and 2025 together should give a margin of about ±0.2 on the gain and ±0.09 on the slope.

### Predicted and actual on 2023

| Tenth | Predicted wOBA | Actual wOBA |
| --- | --- | --- |
| Lowest | .265 | .268 |
| 2 | .287 | .296 |
| 3 | .298 | .307 |
| 4 | .308 | .310 |
| 5 | .316 | .318 |
| 6 | .324 | .321 |
| 7 | .332 | .327 |
| 8 | .342 | .339 |
| 9 | .353 | .349 |
| Highest | .376 | .359 |

Ejected starts were removed after the first scoring, which moved no result by more than 0.02. The velocity, boosting and earlier-season block tests were run just before that.

The order is right throughout. The miss is mostly in the toughest spots, where starters did better than predicted. That matters here, because those are the spots where the model would favour a pull.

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

## Does the simple model leave accuracy behind?

No. A boosted model with the same inputs did worse on 2023: log loss was 0.77 ± 0.53 thousandths higher and wOBA error 0.15 ± 0.16 higher. The number of trees was chosen on 2022.
