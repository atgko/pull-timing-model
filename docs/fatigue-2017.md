# Do Savant's fatigue signals add anything? 2017 season

**Date:** 2026-12-22. Exploratory: these signals were chosen and tested on the same season, so the velocity result needs confirming on a fresh one.

## Data check
2,430 of 2,430 games. 20,514 of 20,517 pitching appearances match Retrosheet, and 99.3% have identical pitch counts.

## How starters fade
In starts of 90 or more pitches (about 2,850), main-fastball speed against the pitcher's own innings 2 to 4:

| Pitches | 1-15 | 16-30 | 31-45 | 46-60 | 61-75 | 76-90 | 91-105 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Change (mph) | +0.08 | +0.11 | +0.05 | +0.02 | -0.17 | -0.26 | -0.19 |

The average drop is small. Starters who faded badly were often gone before 90 pitches, so this understates it.

## Does fading predict worse results?
46,659 plate appearances from the 4th inning on, second time through or later. Adjusted for pitcher, batter, same hand, pitch count and third time through. "Results" are expected wOBA on batted balls and actual wOBA otherwise.

- **Velocity: yes.** Each 1 mph lost goes with about 11 more wOBA points (95% interval 5 to 18). April to June gives 10 and July to October gives 12.
- **On unseen halves of the season,** adding velocity alone looks slightly helpful but is not conclusive (gain 37, standard error 22). Adding all six signals makes them worse (-34, standard error 34).
- **Spin, extension and release point:** no clear effect. **Distance from the middle of the zone:** small, and in the direction of missing more being better for the pitcher, so it is not a fatigue signal as measured.
- **Big drops are rare:** 6% of these plate appearances come with a drop of 1 mph or more, and 1.5% with 1.5 mph or more. There are too few of the largest drops to say anything about them.

## How many seasons?

| League seasons | Precision on the velocity effect (points per mph) |
| --- | --- |
| 1 | ±6.4 |
| 2 | ±4.5 |
| 3 | ±3.7 |
| 5 | ±2.9 |
| 12 | ±1.8 |

This assumes other seasons are as noisy as 2017.

## Injury exits
Savant shows 33 starters leaving in the middle of an at-bat in 2017. Retrosheet credits those at-bats to the reliever and shows none. An exit like that suggests an injury, but the causes have not been checked. Where we have Savant data, use this to flag starts for review.
