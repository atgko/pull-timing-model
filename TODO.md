# TODO

What's next on the model, in order. Last updated 2026-12-23.

- Website tasks: `Portfolio Site Backlog.md` in the Obsidian vault
- What happened and why: `Dev Log/` in the vault
- Rules for modeling choices: the [PRD](Pull-Timing%20Model%20PRD.md)

## Decided 2026-12-23

- **Hidden form:** report teams against the league average only. No claim that managers as a group are early or late.
- **Gate 1:** the pass marks stay as they are.
- **Projecting past the exit:** up to 6 batters, no extra fatigue.
- **Exits:** leave out injuries and ejections.

## Needs your review

Work is on the branch `feat/outcome-model`, not pushed or merged. No pull timing has been calculated from real starts, so these choices are still blind.

- [ ] **1. If Gate 1 is missed:** proposed: publish the result as it is, then treat any rework as version 2 and test it on a season not used yet
- [ ] **2. Bullpen cost:** 0.02 runs, shown from 0 to 0.05. This is the cost to tomorrow's bullpen, separate from runs scored today. See [docs/bullpen-cost-evidence.md](docs/bullpen-cost-evidence.md).
- [ ] **3. Actual runs:** proposed: show them beside the score, not in it
- [ ] **4. Bullpen days:** proposed: leave out a start when most of his last five appearances that season were in relief and none passed 59 pitches. The current rule misses about 70 to 110 of these in a full season.
- [ ] **5. Four Blue Jays judgment calls** in [docs/jays-exits.md](docs/jays-exits.md). Proposed: keep them in and show results both ways.
- [ ] **6. Baselines:** happy with talent plus a single step at 100 pitches or the third time through? All of them now include lineup slot, park and home or road.
- [ ] **7. What counts as a result worth writing about,** including a null result

## Pick up here

- [ ] **Fix the intervals.** Use more refits, handle the first-crossing problem, and include uncertainty in each pitcher's true talent
- [ ] **Estimate how much form matters:** does a starter's day so far predict his next batters, in 2015 to 2022?
- [ ] **Rerun the planted-effect test on team comparisons,** including teams that read form better than others. See [docs/planted-effects.md](docs/planted-effects.md).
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
