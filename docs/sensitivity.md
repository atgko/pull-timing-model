# Do the results depend on our settings?

**Date:** 2026-12-23. One simulated league of 30,000 starts, scored again with one setting changed at a time. No real pull timing was used.

**No change turned an early team into a late one, or the reverse.** "Same call" means the team-season stayed early, late or a close call.

| Measure | Change | Match with the headline version | Same call |
| --- | --- | --- | --- |
| Runs lost | Bullpen cost 0 | 0.97 | 92% |
| Runs lost | Bullpen cost 0.05 | 0.98 | 92% |
| Runs lost | 3 batters past the exit | 0.98 | 94% |
| Runs lost | 9 batters past the exit | 1.00 | 96% |
| Runs lost | One-batter window | 0.99 | 97% |
| Exits | Much weaker or stronger smoothing | 1.00 | 98 to 100% |
| Exits | Without the day so far | 0.98 | 93% |
| Exits | Without bullpen detail | 0.91 | 89% |
| **Exits** | **Without starter ratings** | **0.75** | **81%** |

- Exits against the average manager do not use the bullpen cost, the window or the batters past the exit, so those cannot change the headline.
- Starter ratings matter most. Without them, a team with good starters looks patient. If our ratings miss something about a rotation, its manager gets the credit or the blame.
- These ranges leave out model error, so they are a little narrow for runs lost.

**Not tested yet:** the reliever actually used, and how hard ratings are pulled toward average. Both only affect secondary results or need real starts, so they come after Gate 1.

Script: `exploratory/sensitivity.py` in the data folder.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
