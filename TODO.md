# TODO

What's next on the model, in order. Last updated 2026-12-24.

- Website tasks: `Portfolio Site Backlog.md` in the Obsidian vault
- What happened and why: `Dev Log/` in the vault
- Rules for modeling choices: the [PRD](Pull-Timing%20Model%20PRD.md)

## Decided 2026-12-23

- **Hidden form:** report teams against the league average only. No claim that managers as a group are early or late.
- **Gate 1:** the pass marks stay. A miss is published as it is. Any rework becomes version 2, tested on a season not used yet.
- **Bullpen cost:** 0.02 runs, shown from 0 to 0.05.
- **Actual runs:** shown beside the score, not in it.
- **Projecting past the exit:** up to 6 batters, no extra fatigue. Also show 3 and 9.
- **Left out:** injuries, ejections and bullpen days. Four Blue Jays close calls stay in, shown both ways. Lauer on April 5, 2026 is out.
- **Day so far:** goes into the model.
- **What the project reports:** exits against the average manager first, then runs lost to timing. The PRD is updated.

## Results are in

Nine of 30 teams stand out over 2015 to 2025. The Rays and Dodgers are quickest, and the Blue Jays are average. Gate 1 was missed on calibration. See [docs/results-2026.md](docs/results-2026.md) and [docs/gate-1.md](docs/gate-1.md).

## Needs your review

- [ ] **1. LinkedIn post:** [draft](docs/linkedin-post.md) and [chart](docs/images/league-chart.png). Make it sound like you.
- [x] **2a. Merge the work into `main`.** Done 2026-12-24, with the [leverage study](docs/leverage-study/RESULTS.md).
- [ ] **2b. Make the repo public?** It is still private.

## Pick up here

- [ ] **Blue Jays both ways:** with and without the hand-checked injury exits and close calls
- [ ] **Two sensitivity checks:** reliever actually used, regression strength
- [ ] **Web story** on the portfolio site, from `results/league.json`
- [ ] **Pulled versus not-pulled comparison** (full version only)
- [ ] **Version 2:** fix the calibration, tested on a season not used yet

## Can wait

- [ ] **Blue Jays 2025 Savant games:** go-ahead under MLB's terms (see [docs/terms-log.md](docs/terms-log.md)). Less needed now, because nothing from Savant is in the model.

## Don't forget

- Gate 1 has been run. 2024 and 2025 can no longer test a new version.
- Savant is approved for 2017, 2023 and 2026 only, and all three are downloaded.
- Data lives in `C:/data/pull-timing` and never goes to GitHub.
- Heavy steps need 1.5 to 2.5 GB of free memory. Run one at a time, and close other programs first.

## Done

- [x] Model frozen, Gate 1 run once, league report and chart made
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
- [x] Gate 1 and league report built and rehearsed. The report writes one JSON file for the website
- [x] Sensitivity checks on settings ([docs/sensitivity.md](docs/sensitivity.md)) and model card
- [x] Day so far switched on and 2023 rescored
- [x] Exits against the average manager and runs lost to timing built, and tested on simulated leagues
