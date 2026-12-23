# Planted-effect test: can the pipeline find habits we planted?

**Date:** 2026-12-22. **Result: not passed.** It found the planted habit in 3 of 5 simulated leagues. This was a first run with trial settings (bullpen cost 0.02 runs, projection cap 6 batters). Those settings are placeholders, not decisions.

## How it works
It starts from real starts, lineups and bullpens from 2015 to 2022. Results after the first time through are simulated from a known model, and simulated managers pull early or late on purpose. The pipeline is refitted on the simulated results alone. A habit counts as found if the true value is inside the 95% interval.

All numbers are average batters late, measured against the true value in the "no habit" league. They say nothing about real managers.

| Simulated league | Planted | Recovered | Interval | Found? |
| --- | --- | --- | --- | --- |
| No habit | 0.00 | -0.47 | -0.45 to +0.30 | Yes |
| Small, late | +0.44 | +0.46 | +0.01 to +1.46 | Yes |
| Large, late | +2.20 | +1.78 | +1.27 to +2.21 | Yes |
| Large, early | -1.06 | -0.69 | -0.82 to +0.13 | **No** |
| No habit, but the manager sees the starter's form that day | +0.31 | -1.13 | -1.68 to -0.11 | **No** |

Planted averages are smaller than the shifts given to the managers (1 and 4 batters), because exits are limited to the simulated stretch and early pulls are counted only up to the cap.

## Reading it
- **The order comes out right.** Late leagues look late and the early league looks early.
- **The last row is the serious one.** If managers can tell when a starter is sharp and leave him in, the model reads good late results as "this starter doesn't fade" and calls managers about 1.4 batters too early. Real managers probably do this to some degree. The size used here is an assumption, not a measurement.
- **Large habits are pulled toward zero,** by about 0.4 batters.
- **The bootstrap interval is not reliable yet.** In the first row the estimate falls just outside its own interval. The pull point is the first crossing of a line, so extra noise shifts it instead of only widening it. There were also only 12 refits per league, too few for a dependable 95% interval.

## What this means
**Do not run Gate 1 or look at team results until this is dealt with.** Comparing teams with each other is safer than saying managers as a group are early or late, because an error shared by every team cancels out. It cancels only if teams read form equally well.

## To rerun
`uv run pull-timing-planted --cost 0.02 --cap 6 --draws 12` takes about 40 minutes and 1.5 GB of memory.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
