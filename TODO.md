# TODO

What's next on the model, in order. Last updated 2026-12-22, evening.

- Website tasks: `Portfolio Site Backlog.md` in the Obsidian vault
- What happened and why: `Dev Log/` in the vault
- Rules for modeling choices: the [PRD](Pull-Timing%20Model%20PRD.md)

## Needs your review

Work is on the branch `feat/outcome-model`, not pushed or merged. No pull timing has been calculated from real starts, so these choices are still blind.

- [ ] **1. The planted-effect test failed 2 of 5 cases.** If managers can see a starter's form that day, the model calls them about 1.4 batters too early. Choose one:
  - **Recommended:** report teams against the league average only, and don't claim managers as a group are early or late
  - Try to correct for it first (adds time, may not work)
  - Rescope to the prediction result and the reproduction

  See [docs/planted-effects.md](docs/planted-effects.md).
- [ ] **2. Near miss at Gate 1.** On 2023 the model beat every baseline, but its lead over "third time through" just misses being clear of zero (0.26 ± 0.28), and its calibration slope is 0.80 against a floor of 0.9. Across four earlier seasons it clears both (0.38 ± 0.15, slope 0.95). Decide now what happens if 2024 and 2025 land just outside. **Recommended:** keep the pass marks, judge both seasons together, and publish a near miss as a near miss. See [docs/outcome-model-2023.md](docs/outcome-model-2023.md).
- [ ] **3. Bullpen cost.** Proposed: 0.02 runs, shown from 0 to 0.05. See [docs/bullpen-cost-evidence.md](docs/bullpen-cost-evidence.md).
- [ ] **4. Projecting past the exit.** Proposed: up to 6 batters, with the pitch count growing at his own pace and no extra fatigue. The model sees almost no harm in high pitch counts, so this is kind to starters.
- [ ] **5. Blue Jays exits.** Confirm the 6 starts to leave out and the 4 judgment calls in [docs/jays-exits.md](docs/jays-exits.md). 19 more have not been looked up.
- [ ] **6. Baselines:** happy with talent plus a single step at 100 pitches or the third time through? All of them now include lineup slot, park and home or road.
- [ ] **7. What counts as a result worth writing about,** including a null result

## Pick up here

- [ ] **Fix the intervals.** Use more refits, handle the first-crossing problem, and include uncertainty in each pitcher's true talent
- [ ] **Deal with form,** depending on your answer to 1, then rerun the planted-effect test until it passes
- [ ] **Sensitivity checks:** one-batter window, cost range, reliever actually used, regression strength
- [ ] **Apply the confirmed Blue Jays exits** to the data
- [ ] **Pulled versus not-pulled comparison** (full version only). Held back because it would hint at league results before the bullpen cost is set.
- [ ] **Finish the model card** ([draft](docs/model-card.md))

## Then

- [ ] **Freeze the model, then run Gate 1 once** on 2024 and 2025
- [ ] **Only then:** Blue Jays 2026 deep dive, 2025 spotlight and league chart
- [ ] **Export results** as one JSON file for the website

## Can wait until the model is frozen

- [ ] **Blue Jays 2025 Savant games:** go-ahead under MLB's terms (see [docs/terms-log.md](docs/terms-log.md)). Less needed now, because nothing from Savant is in the model.

## Don't forget

- 2024 and 2025 stay held out, and no Blue Jays 2025 or 2026 results until the model is frozen.
- Savant is approved for 2017, 2023 and 2026 only, and all three are downloaded.
- Data lives in `C:/data/pull-timing` and never goes to GitHub.
- Heavy steps need about 1.5 GB of free memory. Run one at a time.

## Done

- [x] Reproduced the 2017 times-through-the-order result
- [x] Savant 2017, 2023 and 2026 downloaded, and every pitching appearance matched to Retrosheet
- [x] Decision points built, 2015 to 2026, with ejections flagged
- [x] Velocity retested on 2023: not confirmed, left out ([docs/velocity-2023.md](docs/velocity-2023.md))
- [x] Relievers rated, with who was rested before each game
- [x] Baselines built and scored on 2023, now with park and home or road
- [x] Outcome model built. Handedness kept; bullpen state, velocity and boosting dropped
- [x] Reliever model, decision value and pull point written and tested on made-up data
