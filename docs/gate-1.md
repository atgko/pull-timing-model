# Gate 1: missed on calibration

**Date:** 2026-12-23. Run once on 2024 and 2025, from commit `14f22a7`. The rules were fixed first in [freeze.md](freeze.md).

**The model predicts better than every pull rule, but it is too sure of itself.**

| Test | Result | Needed | Met? |
| --- | --- | --- | --- |
| Beats "100 pitches" | +0.43 ± 0.21 | Above zero | Yes |
| Beats "third time through" | +0.31 ± 0.21 | Above zero | Yes |
| Beats the manager rule (pitch count and lead) | +0.34 ± 0.21 | Above zero | Yes |
| **Calibration slope** | **0.82 ± 0.10** | **0.9 to 1.1** | **No** |

Gains are in squared wOBA error per window, times 1,000. ± is a 95% margin, clustered by pitcher.

## What the miss means
- **Its predictions are spread too wide.** When it expects one spot to be 10 points worse than another, the real gap is about 8.
- **It is not one odd season.** The slope was 0.81 in 2023, 0.82 in 2024 and 0.82 in 2025, against 0.96 across four earlier seasons. An earlier note here blamed 2023 mostly on the season. That now looks wrong.
- **Runs lost to timing carries a warning.** It is built on these predictions and may be overstated.
- **Exits against the average manager still stand.** They do not use the reliever model, the bullpen cost or the pull point.

Nothing was changed after seeing this. Any fix is version 2, tested on a season not used yet.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
