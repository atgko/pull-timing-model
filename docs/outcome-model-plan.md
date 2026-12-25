# Outcome model: rules set before fitting

Written 2026-12-22, before any version of the model was fitted. Results go in `outcome-model-2023.md`.

- **Predicts:** the chance of each result (out, strikeout, walk, hit by pitch, single, double, triple, home run) for the starter against each of the next three scheduled hitters. These turn into expected wOBA over the window.
- **Data:** decision points from 2015 to 2022, scored on 2023. 2024 and 2025 are never loaded.
- **Always in the model:** talent of the starter and hitter for strikeouts, walks, home runs and other hits; lineup slot; pitcher at bat; third time through; pitch count; park; home or road; league level that season so far.
- **On trial, one block at a time:** handedness (hand matchup plus each player's own split, pulled hard toward average) and bullpen state (arms rested, how good they are, recent bullpen pitches).
- **Keep rule:** a block stays only if adding it lowers log loss on 2023 **and** lowers it across 2018, 2019, 2021 and 2022, each predicted from earlier seasons only, by an amount whose 95% interval excludes zero. 2020 is too short to score. 2023 alone is too noisy to decide this.
- **Pass mark:** lower squared wOBA error per window than every baseline on 2023, with a paired 95% interval that excludes zero. The baselines get park and home or road too.
- **Velocity:** added on top of the finished model using 2017 only, then scored on 2023. Kept only if 2023 improves.
- **Boosting:** a check on accuracy left behind. It is never published.

## Added 2026-12-23, before fitting: the day so far

The form check on 2015 to 2022 showed that a starter's surprise early in a start carries over to later batters. That is a possible route for selection bias, because managers react to the same results. A new block goes on trial:

- **One input:** the starter's results so far that day against what the model expected of him, in wOBA per batter, pulled toward zero as if he had also faced 240 average batters. The 240 comes from the form check, not from tuning.
- **Same keep rule** as the other blocks.
- **Off by default.** The PRD says results so far are weak evidence and leaves them out, so using this block needs Athavan's approval even if it passes. *(It passed, and was approved and switched on the same day.)*
