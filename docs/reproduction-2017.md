# Reproducing the 2017 times-through-the-order result

**Date:** 2026-12-22. **Result:** pass. Both estimates land inside the paper's intervals, which is the pass mark set in the PRD before the run.

The numbers are the rise in expected wOBA points for an average hitter on the road against an average starter of the same hand.

| | 1st to 2nd time | 2nd to 3rd time |
| --- | --- | --- |
| Paper (Brill, Deshpande and Wyner, 2023) | 13.4 (7.8 to 19.0) | 12.5 (6.0 to 18.7) |
| Ours, same method | 13.4 (6.4 to 20.2) | 12.6 (5.4 to 20.2) |
| Ours, bootstrap, no positive-slope rule | 13.2 (6.5 to 19.3) | 11.1 (5.0 to 18.3) |
| Ours, player quality from earlier appearances only | 13.1 (5.9 to 20.0) | 12.6 (5.2 to 20.4) |
| Ours, earlier appearances only, bootstrap | 12.9 (5.8 to 19.1) | 9.6 (3.3 to 16.8) |

**The sample matches exactly:** 108,519 plate appearances, 691 batters, 315 pitchers and 4,860 starts, with 4,469 starts left after dropping those that ended before 18 batters.

## What we learned

- **The overall decline is solid. How it splits is not.** The paper only allows pitchers to get worse with each batter. Without that rule, the 2017 slopes for walks and singles come out negative, each about 2 standard errors below zero, and the steps at the second and third time through turn positive. So the split between steady fatigue and batter familiarity leans on the rule. This matters for research question 2.
- **A small leak in the published scripts.** The player quality estimate includes the outcome being predicted. Using only earlier appearances barely moves the main results. Without the positive-slope rule it lowers the second step from 11.1 to 9.6. Our own model should use earlier appearances only.

## Differences from the paper

- They sampled the full model with Stan. We use a normal approximation around the best fit, with the positive-slope rule applied. In a check on 300 draws, reweighting to the exact likelihood moved the estimates by less than 0.1 points.
- Our intervals are wider than theirs, by about 23% for the first step and 16% for the second. We have not found out why.
- Bootstrap intervals resample whole starts, 200 times.

## Sources

Brill, R. S., Deshpande, S. K. and Wyner, A. J. "A Bayesian analysis of the time through the order penalty in baseball." Journal of Quantitative Analysis in Sports 19(4), 2023. Data from the authors' [repository](https://github.com/snoopryan123/TTO_).

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
