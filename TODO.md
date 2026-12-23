# TODO

What's next on the model, in order. Last updated 2026-12-22.

- Website tasks: `Portfolio Site Backlog.md` in the Obsidian vault
- What happened and why: `Dev Log/` in the vault
- Rules for modeling choices: the [PRD](Pull-Timing%20Model%20PRD.md)

## Pick up here

- [ ] **Free up memory first.** The steps below load whole seasons. Aim for about 3 GB free (an estimate). Run one heavy step at a time.
- [ ] **1. Check the 2023 and 2026 Savant data against Retrosheet.** `reconcile.py` only covers 2015 to 2019 and needs extending. Check that the data is sound only: no Blue Jays results.
- [ ] **2. Test velocity on 2023.** In 2017, each 1 mph lost went with about 11 more wOBA points (5 to 18). Rerun the same test, unchanged, on 2023. Start from `C:/data/pull-timing/exploratory/signals.py` and `sig2.py`, which are written for 2017. Compare with [docs/fatigue-2017.md](docs/fatigue-2017.md).
- [ ] **3. Join the reliever ratings to the decision points.**
- [ ] **4. Build the main outcome model on Retrosheet** (multinomial logit). Train on 2015 to 2022 and tune on 2023. It has to beat "third time through" in [docs/baselines-2023.md](docs/baselines-2023.md).
  - [ ] Add park and home or road to the baselines too, so the model isn't credited for them
  - [ ] Test whether handedness and bullpen availability each improve predictions, and drop what doesn't
  - [ ] Test whether velocity improves the model where Savant data exists
  - [ ] Check how much accuracy a boosted model would add

## Then

- [ ] **5. Decision value:** starter minus average rested reliever, minus the bullpen cost
- [ ] **6. Pull point:** batters early or late, with intervals, projecting past the exit for early pulls
- [ ] **7. Planted-effect test and sensitivity checks**
- [ ] **8. Pulled versus not-pulled comparison** (full version only)
- [ ] **9. Injuries and ejections:** flag ejections, and hand-check the Jays' 2025 and 2026 starts without looking at model results
- [ ] **10. Model card**
- [ ] **11. Freeze the model, then run Gate 1 once** on 2024 and 2025
- [ ] **12. Only then:** Blue Jays 2026 deep dive, 2025 spotlight and league chart
- [ ] **13. Export results** as one JSON file for the website

## Decisions for Athavan

Needed before any team results are seen:

- [ ] **Baselines:** happy with talent plus a single step at 100 pitches or the third time through, with lineup slot in all of them?
- [ ] **Near miss at Gate 1:** what happens if the calibration slope lands just outside 0.9 to 1.1? One season only measures it to about ±0.15.
- [ ] **Bullpen cost:** the headline value and its low-to-high range
- [ ] **Projecting past the exit:** how far, and what to assume about fatigue
- [ ] **What counts as a result worth writing about,** including a null result

Can wait until the model is frozen:

- [ ] **Blue Jays 2025 Savant games:** go-ahead under MLB's terms (see [docs/terms-log.md](docs/terms-log.md))

## Don't forget

- 2024 and 2025 stay held out, and no Blue Jays 2025 or 2026 results until the model is frozen.
- Savant is approved for 2017, 2023 and 2026 only, and all three are downloaded.
- Data lives in `C:/data/pull-timing` and never goes to GitHub.

## Done

- [x] Reproduced the 2017 times-through-the-order result
- [x] Savant 2017, 2023 and 2026 downloaded; 2017 checked against Retrosheet
- [x] Decision points built, 2015 to 2026
- [x] Fatigue signals tested on 2017: velocity is the only one worth keeping
- [x] Relievers rated, with who was rested before each game
- [x] Baselines built and scored on 2023
