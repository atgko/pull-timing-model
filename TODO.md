# TODO

What's next on the model, in order. Last updated 2026-12-23.

- Website tasks: `Portfolio Site Backlog.md` in the Obsidian vault
- What happened and why: `Dev Log/` in the vault
- Rules for modeling choices: the [PRD](Pull-Timing%20Model%20PRD.md)

## Decided 2026-12-23

- **Hidden form:** report teams against the league average only. No claim that managers as a group are early or late.
- **Gate 1:** the pass marks stay. A miss is published as it is. Any rework becomes version 2, tested on a season not used yet.
- **Bullpen cost:** 0.02 runs, shown from 0 to 0.05.
- **Actual runs:** shown beside the score, not in it.
- **Projecting past the exit:** up to 6 batters, no extra fatigue. Also show 3 and 9.
- **Left out:** injuries, ejections and bullpen days. Four Blue Jays close calls stay in, shown both ways.

## Needs your review

Work is on the branch `feat/outcome-model`, not pushed or merged. No pull timing has been calculated from real starts.

- [ ] **1. Headline measure.** One team-season carries about ±1.9 batters, so few teams would stand out. **Proposed:** test runs gained or lost by pull timing as the headline, with batters early or late beside it. This changes the PRD. See [docs/planted-effects.md](docs/planted-effects.md).
- [ ] **2. Add the day so far to the model?** It passed the rule set beforehand and clears every 2023 baseline, but the PRD leaves it out. **Proposed:** yes. See [docs/outcome-model-2023.md](docs/outcome-model-2023.md).
- [ ] **3. Lauer, April 5, 2026:** two innings while ill. Leave him out? See [docs/jays-exits.md](docs/jays-exits.md).
- [ ] **4. Baselines:** happy with talent plus a single step at 100 pitches or the third time through? All of them now include lineup slot, park and home or road.
- [ ] **5. What counts as a result worth writing about,** including a null result

## Pick up here

- [ ] **Test runs as the headline measure** in the planted-effect test, if you agree to 1
- [ ] **Switch on the day so far,** if you agree to 2, then rescore
- [ ] **Sensitivity checks:** one-batter window, cost range, reliever actually used, regression strength
- [ ] **Pulled versus not-pulled comparison** (full version only). Held back until the model is frozen, because it would hint at league results.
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
- [x] Bullpen days flagged and left out for every team
- [x] Day-to-day form measured ([docs/form.md](docs/form.md))
- [x] Intervals rebuilt, and the planted-effect test redone on team comparisons
- [x] Blue Jays exits recorded in code
