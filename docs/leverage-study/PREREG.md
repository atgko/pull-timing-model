# Pre-registration: the bullpen in big moments

**Date:** 2026-12-24. Written before any bullpen result was split by leverage. This is a separate, exploratory side study. It came after the pull-timing model was frozen, and it does not change that model or its results. The PRD's rule against postseason averages still applies to the main project.

**Question:** was the Blue Jays bullpen good until it mattered, or is a bad run in big moments normal?

**Expected answer:** normal. Athavan agreed on 2026-12-24 to publish that answer. Nothing will be tuned to find a gap.

## What was already known
This is not a fully blind test. These were seen earlier, in exploratory work:
- In 2025 and 2026, Jays first relievers lost 0.46 of the expected leads and later relievers 0.87.
- Jays bullpen ERA ranked 16th in 2025 and 7th in 2026.
- In October 2025 the Jays led in 12 of 18 games when the starter left and won 8 of those. Four of their eight losses began that way.

No one has seen wOBA against expectation split by leverage, for any team. 2026 has been looked at in other ways, so it is a check, not a clean holdout.

## Definitions
| Term | Rule |
| --- | --- |
| Reliever | Any pitcher after the first one for his team that game |
| Starter in relief | More starts than relief outings before that date this season. If he has not pitched this season, last season decides. If neither exists, he counts as a reliever |
| Main result | Leaves out starters in relief. A second version includes them. Both are always shown |
| Plate appearances | Finished ones that count toward wOBA. Intentional walks, sacrifice bunts and interference are left out |
| Also left out | Pitchers at bat, and position players pitching (no starts, and more plate appearances as a hitter than batters faced that season) |
| Outcome | wOBA with the project's fixed 2019 weights, against whoever threw the last pitch |
| Leverage | Measured before each plate appearance, by the method below |
| Bands | Low: under 0.85. Medium: 0.85 up to 1.5. High: 1.5 and up. Very high (2.0 and up) is a secondary line inside high |
| Team | The A's are one team before and after leaving Oakland |

**Leverage method** (`src/pull_timing/winexp.py`). Base-out changes and runs are counted from complete innings 1 to 8, regular seasons 2015 to 2024, so neither Jays season helped to build it. Playing those chances forward gives a win chance for two equal teams, with no home advantage. Leverage is the average size of the change the next batter makes, divided by the average over all regular-season batters. It handles seven-inning games and the runner on second in extra innings, which the postseason does not use. League-wide, its win chances were checked against real results first.

**Expected wOBA.** A linear regression on league relief plate appearances, using only:
- the reliever's rating and the hitter's rating, each as a gap from average
- same hand, left-handed pitcher, and both left-handed
- park, home or road, and the league relief level before that date

Ratings are the project's single wOBA ratings. They use strictly earlier dates, fade old seasons and pull thin records toward average. Intentional walks are out of the ratings too, so observed and expected match. Each season is predicted from a regression fitted on the other seasons from 2015 to 2025. Those fitted weights are league-wide and are the only thing that uses later seasons. Leverage is not an input, so any league-wide effect of big moments shows up in the results.

**Quality groups.** Thirds of relievers by rating, with cut points taken from the previous season.

## Part A: the primary test
**Statistic:** observed minus expected wOBA per plate appearance in high leverage, minus the same in low leverage. Positive means worse in big moments than in small ones.

**One primary test:** the Jays' pooled 2025 and 2026 gap, minus the gap of the other 29 teams over the same seasons.

**Range:** a 95% bootstrap over games, 2,000 draws. Batters in one game share a park, weather and often a pitcher, so games are the natural unit. Resampling pitchers would answer a different question (what if the Jays had other pitchers) and works badly when a few arms take most big moments.

**League context:** the leverage curve and every team-season gap from 2015 to 2025, with 2026 shown separately as a check. 2020 is included and marked as short.

## Part B: October
All rounds, 2015 to 2025. Compared with other postseason teams only.
- **Leads lost per batter faced** after the starter leaves, against expectation. Expected chances come from postseason games of all other teams, given inning, lead, outs, runners and hitter rating.
- **Lead conversion:** games won when the starter left with a lead, against the win chance at that moment and hitter ratings.
- **Relievers used:** both are shown with and without a control for relievers used so far. Losing teams use more relievers, so the controlled version can hide a real problem.
- **Four of eight losses:** how often a postseason team's losses began with a lead, with a range, and the chance of four or more in eight at that rate.

The Jays sample is 18 games. It cannot separate a bad bullpen from a bad week.

## Better than normal?
- **Champions, going in:** regular-season high-leverage wOBA allowed, adjusted for hitters, park and hands but not for how good the relievers are. The 11 champions are compared with the other playoff teams of the same year by picking one playoff team per year at random 10,000 times.
- **What repeats:** how much of the spread in team gaps is more than chance, and whether a team's gap in odd games matches its even games and its next season.
- October results for champions are description only. Winners pitched well that month partly by definition.

Neither result will be worded as good teams being lucky.

## How many comparisons
One primary test and ten secondary ones: 2025 alone, 2026 alone, three quality groups, three October outcomes, champions, and repeatability. All are reported, interesting or not. The ten get a Holm correction. The versions with starters, with very high leverage, and with or without the relievers-used control are robustness checks. They are shown and never promoted to findings.

## What each result would mean
| Result | Allowed wording |
| --- | --- |
| Primary range includes zero | "No evidence of a Jays-specific problem in big moments. A gap smaller than the detectable size cannot be ruled out" |
| Primary range excludes zero, and the detectable gap is 30 points or less | "The Jays did worse (or better) in big moments than other teams, beyond what chance usually gives" |
| Detectable gap is over 30 points | **No Jays-specific conclusion, whatever the range says.** The league is the finding and the Jays are one dot with a range |

The detectable gap is the smallest true pooled gap the primary test would catch 80% of the time. It is measured in `FEASIBILITY.md` before any result. One wOBA point is 0.001.

**Never allowed:** "average" as proof that nothing was wrong, any claim that a manager was right or wrong, or blame for analytics or one person.

## Checks before trusting a null
1. Plant known gaps in the real schedule of batters and confirm they are recovered, with ranges that hold the truth about 95% of the time.
2. Confirm that expected and real wOBA match league-wide across tenths of expected wOBA.

## Part C: Game 7
Description only. Win chance at each pitching change through 11 innings, from the table above without the extra-inning runner. Recollections of the 2025 postseason are checked against the plays and any mismatch is listed.

## If time runs out
The cap is 12 hours of Athavan's time. The champions comparison goes first, then the relievers-used control.

## Deviations
Any later split is logged here and marked exploratory.

**Details settled on 2026-12-24, after approval and before any real result:**
1. **Relievers used, for lead conversion.** No relievers have been used yet when the starter leaves, so this control counts all relievers used in the game. For leads lost per batter it is relievers used so far, as written.
2. **The repeatability test** is whether team-season gaps are further apart than chance alone gives. The two correlations are shown beside it and are not tested.
3. **P-values for the Holm correction.** Gaps use the bootstrap error. October counts use simulated games at the expected chances. The four-of-eight chance is doubled, because it looks in one direction only.

These three were written before the run but committed together with the results code.

**Logged after seeing results:**
4. **Which October version is the main one.** The rules said to show every version but did not name the main one. The code used relievers only, with the relievers-used control, following the main-result rule and Athavan's Phase 0 answer. It matters: Jays leads lost has a p-value of 0.045 there and 0.198 with starters included. Neither survives the correction.
5. **Extra count, exploratory:** how many postseason teams had four or more losses from ahead.
6. **Game 7 win chances are not published.** Part C was run and reviewed, then left out of the write-up on 2026-12-24 at Athavan's request, because it retells the game without changing the finding. The code still produces it.
7. **The October chart shows wins against expected wins,** not the share of losses that began with a lead. Chosen after seeing both. The share depends on how often a team led, so it is the weaker comparison. Both numbers are reported.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
