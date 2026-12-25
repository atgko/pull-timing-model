---
tags:
  - prd
  - baseball
project: "[[MLB - Pitcher Pull Analysis]]"
---

# Pull-Timing Model: PRD

Dec 2, 2026 · @Athavan Elangko

## Summary

The model scores each moment a manager could have pulled a starting pitcher. It reports which teams pull earlier or later than the average manager would in the same spots, and how many expected runs that timing cost, each with an uncertainty range. It judges the decision on what was knowable at the time, never on what happened next.

**Goals**

- Reproduce established results first (the times-through-the-order penalty and the platoon advantage) before trusting any new output.
- Estimate pull timing for every team from 2015 to 2026, the Statcast era, and show the Blue Jays against the league.
- Make matchup (handedness) and bullpen availability explicit model parts, and test whether each one improves predictions.
- Put an uncertainty range on every number, and label calls inside the margin of error as close calls.
- Release the result as an annual season-end report (a "Wrapped"), with a Blue Jays case study as the first edition: the finished 2026 season leads, and a spotlight shows how the model holds up against the 2025 World Series run.

**Non-goals for this version:** live or in-game predictions, automated or live feeds, single-game scorecard design, writing before the model passes Gate 1, claims about why a manager chose what he did, minor leagues, and postseason games in training, averages or rankings (selected 2025 Blue Jays playoff decisions appear as separate case studies).

Status: draft. All thresholds and targets are starting hypotheses, to be revised after the first real data runs.

## Decisions from the December 22, 2026 review

These settle gaps found in the first draft. The sections below are updated to match.

| Topic | Decision |
| --- | --- |
| Priority | Shipping a finished portfolio piece comes first, audience reach a close second |
| Early pulls | Project the starter forward past his actual exit, so early pulls can be counted in batters |
| Pull point | Where the best estimate of decision value, net of bullpen cost, crosses zero. Uncertainty sets the interval and close-call label only |
| Headline reliever | The average rested reliever. The reliever actually used is a secondary view |
| Carryover cost | One headline value fixed before any team results are seen, plus a low-to-high range |
| Published model | Multinomial logit with bootstrap intervals. Boosting is an accuracy check |
| Data | Retrosheet is the base (decision points, bullpen use, lineups, score). Savant is a layer on top (fatigue signals, expected wOBA). The model is run with and without Savant to test what it adds. If Savant falls through, the first edition ships on Retrosheet |
| Data location | Local folder outside OneDrive, set by config. Code goes to GitHub, private if needed; data does not |
| Injury exits | Flagged by rule, with the Blue Jays' 2025 and 2026 starts checked by hand |
| Holdout | 2024 and 2025 stay held out. Freeze, run Gate 1 once, then look at Blue Jays results |
| Repeatability | Split-half correlation is reported as a finding, not a gate |
| First edition | 30-team league chart, Blue Jays 2026 deep dive with a 2025 spotlight, and 2015 to 2025 history. Cards for all 30 teams move to the backlog |
| If the Jays are a close call | Lead with the null result or with the key moments (choose at write-up) |
| Format | Scrolling web story on the existing portfolio site, with guess-then-reveal decisions |
| Gate 2 | Reader feedback with no pass mark |
| Adoption | Primary signal is completed guesses |
| Schedule | Full version, mid February 2027 |
| Working split | Claude codes, tests and models first; Athavan does acceptance testing and questions results along the way |

## Decisions from the December 23, 2026 review

These replace the older wording wherever the two disagree. Simulated seasons showed that batters early or late against the model mostly reflects a team's roster, not its manager's habits.

| Topic | Decision |
| --- | --- |
| Headline | Who pulls early or late **compared with the average manager in the same spots**, in batters. It says who is different, not who is right |
| Second measure | **Expected runs lost to timing**, by the model's own numbers. It says what the difference is worth |
| Batters early or late against the model | No longer a team result. The model's pull point is still used for single moments and the guess-then-reveal cards |
| Claims about managers as a group | None. Teams are only compared with the league average |
| Starter's day so far | Goes into the model as one input, pulled hard toward zero |
| Bullpen cost | 0.02 runs, shown from 0 to 0.05 |
| Projecting past the exit | Up to 6 batters with no extra fatigue. Also shown at 3 and 9 |
| Actual runs | Shown beside the score, never in it |
| Bullpen days | Left out for every team |
| If Gate 1 is missed | Publish it as it is. Any rework is version 2, tested on a season not used yet |

## Research questions and success criteria

Five questions drive the model. Each one maps to a test the model must pass before any writing starts.

| # | Question | What the model must produce |
| --- | --- | --- |
| 1. Fade | At what pitch count or batter count does a starter fall below his own baseline, and which signals move first? | Per-pitcher fade curves for velocity, release point, extension, spin, command and contact quality, with intervals |
| 2. Times through the order | How much of the late-game decline is batter familiarity and how much is fatigue? | Separate estimates of both effects from one model that includes pitch count and times through the order together |
| 3. Pull timing | At each decision point, is the starter or a reliever expected to do better over the next three batters? | Expected runs lost to timing, with an interval |
| 4. Matchup | Does handedness change the decision, and how often do managers pull for it? | An out-of-sample test of whether adding platoon improves next-three-batter predictions |
| 5. Team differences | Do some teams pull earlier or later than the average manager would in the same spots, and where do the Blue Jays sit? | Batters longer or shorter than the average manager by team-season, with intervals, flagged only where the interval excludes the league average |

**Ready to write when all of these hold** (starting hypotheses):

- The model reproduces the direction and rough size of the published times-through-the-order effect.
- On held-out seasons, predicted outcomes match actual outcomes by decile, with a calibration slope between 0.9 and 1.1.
- It beats two simple baselines, a fixed pitch-count rule and a times-through-the-order rule, at predicting the next three batters.
- Team repeatability is measured and reported: first-half and second-half results are correlated. This is a finding, not a gate. A low correlation means teams show no consistent pull tendency, and the report says so rather than ranking them as if they did.
- Every known limit is written in a model card.

## Model at a glance

&#91;embedded content: model flow · 3 inputs, 2 models, 1 decision value\]

The starter and the reliever are scored by the same kind of outcome model; their difference, weighted by leverage, gives the pull point.

## Methodology

The model scores decisions, not outcomes. It estimates how the starter and a reliever were each expected to do at the moment of the decision, using only what was known then.

**Decision points.** A decision point is any plate appearance where the starter is on the mound and the manager could have gone to the bullpen. Include every one from the start of the starter's second time through the order until his actual exit, not only the pulls, or late pulls can't be seen. Exclude openers and bulk-relief games, injury exits, ejections, extra innings and the postseason in v1. Savant does not label injury exits, so flag them by rule (for example, a mid-batter or very early exit followed by a long absence), check the Blue Jays' 2025 and 2026 starts by hand, and show league results with and without the flagged games. Ejections need the same treatment. Flag the shortened 2020 season.

**Robustness subsample and era flags.** Re-run the main results on the subsample Finigan, Mills and Stone used: innings 6 to 8, score within one run, before September. Flag National League games before 2022 where the pitcher's spot in the order could come up, since the universal designated hitter began in 2022.

**Selection bias is the main design problem.** [Brill, Deshpande and Wyner](https://arxiv.org/pdf/2210.06724) dropped games where the starter left before the third time through the order, and note that their decline estimates are probably understated because pitchers who struggle early get pulled. Our design models outcomes only for starters still in the game, and scores every decision point so the late pulls are visible.

**Window.** Compare starter and reliever over the next three batters, or to the end of the half-inning if that comes first. This matches the three-batter minimum (see Matchup). Use the same window for 2015 to 2019 so seasons stay comparable, and run a one-batter version as a sensitivity check.

**Step 1: starter expected outcome.** Predict each upcoming plate appearance from:

- the pitcher's talent baseline on the logit scale: a running average that starts from last season's rate and moves toward the current season's as data arrives, following Brill, Deshpande and Wyner (it predicted better than raw rates)
- the batter's talent against the pitcher's hand
- times through the order, cumulative pitches and lineup slot
- fatigue signals: change in velocity, release point, extension, spin and command over the last 15 to 20 pitches versus the starter's own baseline from innings 2 to 4, using only pitches thrown before the decision point (the first inning is skipped, because a first-inning effect, possibly from the dugout wait, distorts it)
- park and home or road

The outcome is plate appearance run value in wOBA points. For batted balls use expected wOBA from exit velocity and launch angle, which strips out fielding luck (call it Statcast xwOBA; the model's own expected wOBA from predicted outcome probabilities is a separate quantity and is labeled differently). Use actual values for strikeouts, walks and hit-by-pitches. Fit two versions: a multinomial logit with bootstrap intervals, which produces every published number, and a gradient-boosted model, used only to check how much accuracy the logit leaves behind (Brill et al.'s Bayesian model took about 8 hours per chain for one season on a cluster, so run it on a single season, for reproduction only). Their model left out pitch count and pitch-level signals, so adding those is this project's extension.

**Step 2: reliever expected outcome.** Use the same outcome model, with reliever talent from the same in-house prior and handedness against the next three batters. Adjust for availability: days of rest, pitches in the last three days and consecutive-day use. Score two lenses: the average of rested relievers in the pen, which is the headline because it exists at every decision point, and the reliever actually used (the realized decision), which is a secondary view.

**Step 3: decision value.** Decision value is the starter's expected runs allowed minus the reliever's over the window, minus a bullpen carryover cost, since using a reliever today costs availability tomorrow. Treat that cost as a parameter: fix one headline value before seeing any team results, and show how conclusions move across a low-to-high range. Version 1 sums expected wOBA differences. Version 2 simulates the base-out sequence to get runs and win probability, scaled by leverage. A positive value means pulling would have helped. The carryover cost is not optional: in Finigan, Mills and Stone's model, the best pull point is where the reliever beats the starter by at least that cost, so a small positive gap before netting it out is not a late pull. Report results in win probability as well as runs, since the papers use different objectives.

**Step 4: pull timing.** The model's pull point for a start is the first decision point where the best estimate of decision value, net of the carryover cost, is above zero. Uncertainty does not move the pull point, because requiring the edge to clear its own noise would delay the model and make managers look early. Batters early or late is the actual pull point minus the model's, counted in batters faced, with an interval from a bootstrap. If the interval includes zero, the call is a close call.

**Step 5: the average manager.** For one season at a time, fit the chance of a pull at each decision point from what the manager could see (pitch count, batters faced, score, inning, runners, results so far, starter and hitter ratings, bullpen state). Fit the batters a starter usually still faces if he is left in. Leaving him in where the average manager often pulls counts as longer, and pulling him where the average manager rarely does counts as shorter. This uses no reliever estimate, bullpen cost or pull point. The pitcher's usual pitch count is left out, because it is partly his manager's doing.

**Step 6: runs lost to timing.** Each batter faced on the wrong side of the model's numbers costs the size of the edge at that moment. Actual results are never used. Noise can only add to this total, so its level runs high and teams are compared with the league average.

**Projecting past the exit.** When the starter leaves before the model would have pulled him, the pull point is not observed. Project him forward against the next hitters in the lineup, advancing pitch count and times through the order, until decision value crosses zero or a cap is reached. This is an extrapolation: early calls carry wider intervals, are labeled as projected, and fatigue signals after the exit are assumed rather than measured. Fix the cap and the fatigue assumption before seeing team results, and report how many starts hit the cap.

**Second design: pulled versus not pulled.** As a cross-check, compare starters pulled at a decision point with starters left in at similar ones, in the style of Finigan, Mills and Stone: fixed effects for score, inning and base-out state, and controls for pitch count relative to the pitcher's usual exit point, recent fastball velocity against his innings 2 to 4 baseline, same-hand batters among the next three, and bullpen pitches over the previous two days. Add whether the opposing starter was already pulled as a context flag, since a pull was 5.3 points more likely after that, which looks like conformity. This design is in the full version only (see Milestones).

**Prior work, now read in full.** [Finigan, Mills and Stone](https://www.sloansportsconference.com/research-papers/pulling-starters) (Sloan 2018) used pitch-level Statcast data from 2008 to 2017 and found almost no effect of pulling the starter on win probability (95% interval about -1.4 to +1.8 points) and roughly two points lower odds of allowing a run in that inning. They conclude that managers pull approximately optimally; a later 2020 version words this as approximately Bayesian-optimal. Brill, Deshpande and Wyner found a steady decline in pitcher performance and no cliff at the third time through the order. Ganeshapillai and Guttag (the MIT study) found starters left in past the model's recommended point allowed runs more often, but their abstract and body disagree on key figures (60% versus 31.5% of such innings with a run, 48% versus 66% of decisions that differ), so those numbers are not cited here. Willie and Salmon is inspiration only: its fatigue signal rests on a few dozen starts per pitcher. Full titles are under References.

## Matchup methodology

Matchup is a real input, but it is second-order. The model treats "bring in a lefty to face a lefty" as a hypothesis to test, and keeps it only if it improves out-of-sample prediction.

**The rule that shapes everything.** MLB's [three-batter minimum](https://www.mlb.com/glossary/rules/three-batter-minimum) requires a pitcher to face at least three batters or finish the half-inning, with exceptions only for injury and illness. It replaced the one-batter rule after 2019. A reliever who enters for one lefty now also faces the next two hitters, so the right question is not "does he beat this batter" but "does he beat the starter over the next three." That is why the decision window in Methodology is three batters. The 2015 to 2019 seasons predate the rule, so they are scored with the same three-batter window for comparability and flagged as a different rules era.

**Estimating a batter-pitcher matchup.** Use the odds ratio method (also called log5), described in a [Baseball Prospectus explainer](https://www.baseballprospectus.com/?p=12210):

1. Convert the batter's rate, the pitcher's rate and the league rate for the event to odds.
2. Multiply the batter's odds by the pitcher's odds divided by the league odds.
3. Convert back to a probability.

In that article's made-up example, a 22% strikeout pitcher against a 32% strikeout hitter in a 15% league gives about 43%. Run it for each outcome (strikeout, walk, hit by pitch, single, double, triple, home run, in-play out) so the probabilities can be turned into expected wOBA. Inputs are true talent estimates, not raw season stats.

**Known bias, and the fallback.** A [Journal of Sports Analytics paper](https://content.iospress.com/articles/journal-of-sports-analytics/jsa0005) found that log5 overstates low-probability events, mostly for outliers, with the bias growing as an event's probability moves away from 50%. Home runs were hit hardest and batting average only modestly. Our outcomes are mostly mid-range, so the effect should be small, but home runs are exactly where it bites. Version 1 uses odds ratio, then checks it against the paper's Morey-Z alternative on home runs and strikeouts, and keeps whichever predicts held-out seasons better.

**Scope of that evidence.** Morey and Cohen tested home runs only, on pooled groups of outlier batters and pitchers (343 to 673 plate appearances a season) using raw rather than regressed rates. Treat the finding as a warning, not a ruling: compare odds ratio, Morey-Z and a logit-additive model (each outcome's log-odds as the sum of batter and pitcher effects, as in Brill et al.) on held-out seasons, standardizing rates within each league-season.

**Platoon splits must be regressed hard.** A hitter's or pitcher's split from one or two seasons is mostly noise. Plan to shrink each player's observed split toward a population split by handedness, using a stabilization sample, with the amount of shrinkage as a tuned parameter. Starting points from the sabermetric literature (unconfirmed: none of the papers read for this project supports them, so confirm against The Book or derive the stabilization points from our own data before use): lefty batters need roughly 1,000 plate appearances against a hand before their split is half signal, righties around 2,000, and pitchers 500 to 700. Practical consequence: the average pitcher's platoon effect is modest, and a specific reliever's edge over a specific batter is smaller than the raw numbers suggest.

**Matchup variables in the model.**

- Batter hand against pitcher hand, with switch hitters assigned the opposite side of the pitcher
- Regressed platoon split for batter and pitcher
- Starter's repertoire against the batter's handedness (a fastball-heavy righty against a lefty bat)
- Number of lefties and righties among the next three scheduled hitters, including the pinch-hit risk
- Whether the opposing manager can counter with a bench bat, which limits how much a platoon pull gains

**Bullpen weight.** The reliever side carries its own constraints: who is rested, who has been used on consecutive days, who the manager saves for leverage, and how many arms remain if the game goes long. Handle these in two layers. First, a pool lens that uses the average rested reliever, so the score does not depend on knowing the manager's mind. Second, a realized lens that scores the pitcher he actually brought in. A big gap between the lenses is itself a finding: it separates "pulled too early" from "pulled for the wrong arm." Weight the whole comparison by [leverage index](https://www.mlb.com/glossary/advanced-stats/leverage-index), where 1.0 is a neutral situation, so a mistake in a tied eighth counts for more than one in a blowout.

**Tests that decide whether matchup stays.** Add the platoon features to a model without them and compare held-out log loss and calibration. Check whether platoon-driven pulls (a lefty relieving for a lefty) show a measurable gain over the next three batters versus similar situations where the starter stayed. If neither shows up, matchup drops to a footnote.

## Data sources and stats needed

Everything below is free, and the core build uses Retrosheet as the base and Savant as a layer on top. Pitchers are matched across the two by game, side and order of appearance. It starts with 2015 to 2025 pitch-level data, adds the finished 2026 season, and grows only if the model earns it. Talent priors and park factors are computed in-house from the Savant data, so there is no FanGraphs or Baseball Reference dependency.

**Sources.**

| Source | Used for | Notes |
| --- | --- | --- |
| [Baseball Savant Statcast search and CSV](https://baseballsavant.mlb.com/csv-docs) | Pitch-level data, 2015 onward, and the base for all priors and park factors | Column definitions are in the CSV docs. Downloads are capped at 25,000 rows, so pull one day at a time and cache each pull. Call the CSV endpoint directly; [pybaseball](https://github.com/jldbc/pybaseball) is a convenience only. |
| Retrosheet season files | The base: decision points, pitch counts, bullpen use, lineups, handedness and score | Free, with a required attribution notice wherever its data is used. See the [Retrosheet notice](https://www.retrosheet.org/notice.txt). Listed through 2026, including the postseason. Pitches are repeated when something happens mid-at-bat, so count them once. |
| Chadwick Bureau player register | Fallback for matching player IDs | Pitchers already match by order of appearance. |
| MLB Stats API | Optional: schedules and rosters, only if Savant leaves a gap | Free with no key, but every response carries an MLB Advanced Media copyright notice. See Risks. |
| Not used: FanGraphs and Baseball Reference | Nothing in the core build | FanGraphs says it does not support scraping or API access, and Sports Reference says not to build tools from data scraped from its sites (both as shown in search results, not read in full). |

**Savant columns the model needs.**

| Group | Columns |
| --- | --- |
| Game state | game\_pk, game\_date, inning, inning\_topbot, outs\_when\_up, balls, strikes, on\_1b, on\_2b, on\_3b, home\_score, away\_score |
| Players | pitcher, batter, stand, p\_throws, at\_bat\_number, pitch\_number |
| Fatigue and stuff | release\_speed, release\_pos\_x, release\_pos\_z, release\_extension, release\_spin\_rate, pfx\_x, pfx\_z, pitch\_type |
| Location | plate\_x, plate\_z |
| Familiarity | n\_thruorder\_pitcher, pitcher\_days\_since\_prev\_game |
| Outcomes | events, description, woba\_value, woba\_denom, estimated\_woba\_using\_speedangle, launch\_speed, launch\_angle, delta\_run\_exp |

**Derived stats.**

- Talent priors for pitchers, batters and relievers: weighted prior seasons regressed toward the league mean (Marcel style), computed from Savant
- Cumulative pitch count and batters faced by the starter at each plate appearance
- Change in velocity, extension and release point over the last 15 to 20 pitches versus the starter's own innings 2 to 4 baseline, using only pitches before the decision point
- Wobble in command: spread of plate location against the pitcher's own baseline
- Pitch mix shift by time through the order
- Run expectancy for each base-out state, built from the same seasons (RE24)
- Leverage index and win probability for each decision point, from a standard table
- Reliever availability: days of rest, pitches thrown in the last one and three days, consecutive days used
- Park factor, computed from the same pitch data, and home or road for the half-inning

**Data quality checks before any modeling.**

- Reconcile pitch counts and batters faced against box scores for a sample of games
- Confirm that missing Statcast fields (early seasons, spring-training-style gaps, tracking outages) are flagged, not silently filled
- For every season, compare pitch counts and batters faced between Savant and Retrosheet for every pitcher. Leave out Savant's automatic balls and strikes, which nobody threw
- Freeze a raw snapshot and a processed snapshot, with the pull date written into the filename, so results can be reproduced

**Storage.** Keep raw and processed data in a local folder outside OneDrive, set by a config value, and store it as Parquet to save disk space. Code goes to GitHub; data never does.

**Attribution.** Retrosheet requires its notice to appear wherever its data is used, so the case study and the model card both carry it. A data-terms check goes into the risks section.

## Validation plan

The goal is to find out whether the model is right before anyone sees a scorecard. Every test below is written down before it is run, so a bad result can't be quietly reworded into a good one.

**Split the data by time, never at random.** Train on 2015 to 2022, tune on 2023, and hold out 2024 and 2025 untouched until the design is frozen. Freeze the model, run Gate 1 once, and only then look at Blue Jays results for 2025 or 2026, with no tuning afterward. Results for 2015 to 2022 come from seasons the model was trained on, so label the history section that way. Random splits leak: the same pitcher and the same game would sit on both sides.

**Tests, in order.**

| Test | What it checks | Pass mark |
| --- | --- | --- |
| Baselines | Does the model beat "pull at 100 pitches", "pull at the third time through the order" and a manager model (a logistic fit on pitch count and score, which reproduced managers' decisions in about 95% of innings in Ganeshapillai and Guttag) at predicting the starter's next-three-batter outcome? | Lower held-out error than all three, judged on paired differences with an interval that excludes zero |
| Calibration | When the model says the starter will allow X, does he? Binned predicted versus actual wOBA, and a calibration slope | Slope between 0.9 and 1.1 |
| Split-half reliability | Does a pitcher's early or late pull tendency repeat? Split each starter's games into odd and even, correlate the per-start scores | None: reported as a finding, not a gate |
| Planted-effect test | Simulate seasons with known pull-timing effects (none, small, large), run the whole pipeline, and check it recovers them. Brill, Deshpande and Wyner did this for their model. | Recovers each planted effect within its interval; full version only |
| Ablations | Remove fatigue signals, then matchup, then bullpen availability, one at a time | Each kept feature improves held-out log loss; otherwise it is dropped |
| Known cases | Replay famous pulls and stays (for example high-profile postseason exits, which are out of scope for scoring but fine as sanity checks) | Model output is explainable, not necessarily agreeing |
| Sensitivity | Window of one versus three batters, carryover cost range, reliever lens, regression strength | Headline conclusions don't flip across the plausible range |

**What a result looks like.** The main output is a season report. For each team, report batters longer or shorter than the average manager, then expected runs lost to timing, each with an interval and set against the league. For each pitcher, report the same, with a close-call label where the interval includes zero. For single starts, report batters early or late with an interval, plus the share of decision points where the model was confident. With about 30 starts per rotation spot, expect wide intervals for single pitchers and tighter ones for teams and full seasons. Say so on every output.

**Guarding against hindsight.** Features use only information available at the decision time. The reliever's actual performance is never an input to the starter's score. The one place the realized result appears is the realized lens, and it is labeled as such.

**Guarding against selection.** Starters who are left in tend to be the ones doing well, which flatters the "stay in" side. The model is evaluated at every decision point, and results are shown separately for decision points where the starter was removed and where he stayed.

**Model card.** Before any public output, publish a short card: data and date range, features, what the model cannot see (injuries, bullpen warmups, the manager's plan, clubhouse information), known biases, and each result with its interval.

**Sample-size honesty.** One game is a story, not a test. Anything shown for a single game carries the interval and a plain-language call (clear early pull, clear late pull, close call), never a bare number. Season and team results lead.

## Critiques and context flags

The model reports what the numbers favored. It does not rule on whether a manager was right. Sports decisions carry goals the model doesn't score, and a fair critic will say so, so this section sets out the position before anyone else does.

**What the model claims.** The expected runs allowed by the starter and by a reliever over the next three batters, their difference, and an interval. It does not claim a manager made a mistake. Outputs say "the model favored" or "flagged for review", never "wrong", "mistake" or "should have".

**Price the deviation.** Every flagged decision shows its cost in expected runs (and in win probability once version 2 exists): "leaving him in cost about X." Whether a no-hitter, a milestone or a player's trust is worth X is a values call, and the report leaves it to the reader. If X is small, say so. Report average cost per flagged decision by team and season, not just the direction.

**Start from the null that managers are about right.** The Sloan paper by Finigan, which I have only read in summary, found calls to the bullpen approximately optimal. So the default hypothesis is that managers are fine, and the model has to show deviations that cost more than noise.

**Test whether the gut has information.** When a manager's call departs from the model, compare what happened next with the model's prediction at that moment. If outcomes beat the prediction after departures, managers are using information the model lacks, and that is a finding. If there are too few departures to tell, say the result is inconclusive.

**Context flags.** Derived from pitch data and game logs where possible:

- No-hitter or perfect game in progress (hits and baserunners so far, from event data)
- Season-high or career-high pitch count
- Return from injury or a known innings limit (from game logs; marked unknown where it can't be derived)
- Doubleheader, short rest, or a heavily used bullpen the day before

Flagged decision points stay out of the headline averages, get their own table, and are shown with their context. In version 1 the flags are for reporting, not inputs to the outcome model. A no-hitter changes the manager's objective, not the expectation: results so far are weak evidence of true talent, and the model scores expected quality, so it says what it would say anyway.

**Likely critiques and planned answers.**

| Critique | Planned answer |
| --- | --- |
| "What about the no-hitter?" | Flagged, priced in runs and reported separately. The values call is left to the reader |
| "The manager knows his guys and the injuries" | Listed as a blind spot, and departures are tested for hidden information |
| "That's hindsight" | Features use only what was known at the decision time, and the reliever's later results never enter the starter's score |
| "Small sample" | Season and team results lead, every number has an interval, and close calls are labeled |
| "You ignored the bullpen" | Two reliever lenses, an availability adjustment, and the carryover cost shown across a range |
| "You can't price injury risk" | Correct. It is stated as a limit and never claimed |
| "Averages hide situations" | Results are split by inning, score and leverage, with flagged cases shown separately |
| "Analytics can't replace experience" | Not claimed. The output is decision support that shows where the numbers and the call diverge |

**Show the moments.** The report shows a few of the most flagged decisions with their context and asks the reader what they would have done.

## Risks and open questions

| Risk | Why it matters | Plan |
| --- | --- | --- |
| Hindsight and selection bias | Starters left in are the ones doing well, so the data flatters staying in | Score every decision point, separate removed and stayed results, state the limit in the model card |
| Information the model can't see | Injuries, warmups, the manager's plan and clubhouse context drive many real pulls | List these as blind spots; call results "what the numbers favored," never "the manager was wrong" |
| Small samples per pitcher | One starter has about 30 starts a year | Lead with season and team results with intervals; single-pitcher and single-game results carry a close-call label |
| Platoon noise | Individual splits regress heavily, so a matchup edge is easy to overstate | Regress hard, tune shrinkage on held-out seasons, drop matchup if it adds nothing |
| Rules and era change | The three-batter minimum began in 2020, and 2020 was a short season | Flag eras, run the 2020 to 2025 seasons as a sensitivity check |
| Data terms | Savant and the MLB Stats API fall under MLB Advanced Media terms. The notice text I found (an older copy) allows only individual, non-commercial, non-bulk use without written authorization. Retrosheet requires attribution. FanGraphs and Sports Reference discourage scraping | Retrosheet is the base and Savant is a layer. MLB's current terms prohibit automated collection; Athavan accepted that risk on December 22, 2026. Pull slowly, stop if refused, keep raw data private and credit Savant. One pull per season, cached and rate limited. Publish results and code, not raw data. Stay non-commercial. Read the current terms and log them. This is a risk assessment, not legal advice |
| Tooling fragility | pybaseball scrapes sites, has had 403 errors on FanGraphs calls, and its updates lag | Call the Savant CSV endpoint directly, cache every pull, freeze a snapshot |
| Live or automated feed | Highest terms risk and the largest build | Not planned. Revisit only after both gates and a clean terms check |
| First edition (Blue Jays case study) by mid February, with March as the outer limit | Work starts December 22, so the original January target no longer fits the full version | Use the checkpoints below; fall back to the smaller version if the pipeline runs late |
| Scope creep | The pick'em game is the priority project | About 6 to 9 hours a week for baseball, about 60 hours in total for version one, with stage gates (see Milestones) |
| Added scope from the December 22 review | Forward projection, playoff case studies, the 2025 spotlight and an interactive web story are not in the original hour estimates | Re-estimate at the hour 15 checkpoint. If hours run short, cut the interactive layer to static moments before cutting validation |
| Reading the standings into the result | The Blue Jays finished last in 2026 and reached the World Series in 2025, so readers will want pull timing to explain it | Say plainly that the model scores pull decisions and does not explain the standings. Source the injury and batting context before publishing |
| Overconfident claims | A cute "the Jays pull too early" headline outruns the evidence | Publish only intervals and plain-language calls; run the sensitivity checks before any claim |

**Open questions to settle before building.**

- How far forward should a starter be projected past his exit, and what is assumed about his fatigue there?
- The fixed pitch-count and third-time-through baselines are pull rules, not outcome predictions. How do they become predictions of the next three batters, so the comparison is fair? One option is a talent-only model plus a single step at 100 pitches or at the third time through.
- What is the headline carryover cost? The value has to be written down before team results are seen.
- Is the decision window three batters or to the end of the inning? Both get tested, but one is the headline.
- How large is the bullpen carryover cost, and should it differ by game situation? Start with a range, not a point.
- Does fatigue add anything beyond the times-through-the-order effect? [Brill and coauthors](https://arxiv.org/pdf/2210.06724) found a steady decline, not a jump at the third time through. Pitch-level fatigue signals may or may not add to that.
- Are Finigan's and the MIT group's conclusions consistent with ours? Both papers are now read; the open part is whether our decision-value model and a Finigan-style comparison agree. Finigan's interval of about -1.4 to +1.8 win-probability points sets a benchmark, so decide in advance what effect size would count as meaningful.
- Does win probability add enough over wOBA to justify the extra work in version 2?
- What would count as a result worth writing about, including a null result? Decide before seeing numbers.
- A null result does not prove managers are optimal: if small changes in pull timing barely move win probability, a null is expected either way. Say so in the write-up, and avoid calling managers either right or wrong.

**Terms and attribution checklist.** Retrosheet notice in the model card and any post; source and date on every chart; no redistribution of raw data; a line on each page that the numbers are an analysis, not an official MLB product; a terms log kept with the code, listing each source's terms as read, the date read and what the project does because of them.

## Release format: season-end Wrapped

The output is an annual report, not a live product. One batch run after the regular season produces a "your season in pull timing" report, in the spirit of a year-end recap.

**What is in a report.**

- A league table by team: batters longer or shorter than the average manager, then expected runs lost to timing, with intervals
- A Blue Jays 2026 deep dive, with a 2025 spotlight on the World Series run that includes selected playoff decisions, labeled as outside the model's training
- Pull timing across the league from 2015 to 2025, as history
- Backlog: a page or card per team, revisited after the next completed season if the first edition is well received
- The pitchers pulled most early and most late, with close-call labels where the interval includes zero
- A short list of the decision points the model weighed most, shown as guess-then-reveal moments: the situation, "pull or stay?", then the model's view with its interval and what the manager did
- Fade curves for each team against the league, and a short model card

**Why this format.**

- Season-level samples are far larger than single games, so the intervals tighten and the claims hold up better.
- One pull and one run a year is a light data footprint, which fits the terms in Risks.
- The finished 2026 season is available now, so the first edition can ship in mid February. The 2015 to 2025 seasons serve as the backtest and as history on the page.
- A yearly rhythm gives the project a natural cadence for a next edition.

**Order of release.** The season report comes first. Hand-made single-game cards are an optional later layer built from the same model. A live feed is not planned.

**Data policy.** Pull once per season, cache it, publish derived results and code, and keep the raw pulls private.

**Timing.** MLB locked out its players on December 2, which leaves a stretch with no new baseball and suits a release aimed at readers who have nothing else to read. [AP reports](https://www.kctv5.com/2026/12/02/mlb-says-it-is-locking-out-players-advancing-labor-fight-that-risks-2027-season/) the lockout threatens opening day on March 24 and perhaps the whole 2027 season, so the first edition's date does not depend on when games resume. Later editions publish after the World Series, when the season is complete and attention is still on baseball. Graphics use no player photos.

**Launch package.** A scrolling web story on the existing portfolio site, one headline graphic (a league chart of batters longer or shorter than the average manager by team, with intervals and the Blue Jays highlighted), and the repo with the model card. The launch is aimed at Blue Jays fans, LinkedIn and recruiters, and Athavan's own network. One-page cards for every team are on the backlog. A short screen-recorded walkthrough is optional and comes later, only if the graphics get traction.

**Yearly cadence.** Each edition is versioned, with a changelog and rollback notes. The second edition reports what changed after feedback from the first.

**Adoption signals.** The primary signal is how many readers complete the guess-then-reveal decisions, counted with simple anonymous analytics. Shares, replies and repo visits are secondary. Report them honestly, including when they are small.

## Milestones and stage gates

&#91;embedded content: timeline, full version · about 60 hours, a checkpoint, 2 gates, then publish\]

Version one is the Blue Jays case study, built on a league-wide model fitted to all 30 teams. It is budgeted at about 60 hours with a hard stop at 65, and targets release in mid February 2027 at roughly 9 hours a week from December 22. At 6 hours a week the same scope slips to early March. The pick'em game and the AZ-900 come first when time is short, so the plan is built to be steered: scope can shrink at the checkpoints below, and the checks that remain are not softened. A gate that fails pauses the next stage.

**Hour budget.** These estimates are mine, not measured; the first checkpoint tests them.

| Piece | Full version (hours) | Smaller version (hours) |
| --- | --- | --- |
| Data setup: Savant daily pulls with caching, Retrosheet season files | 8 to 10 | 8 to 10 |
| Reproduce the 2017 numbers from Brill, Deshpande and Wyner (their code and data are public) | 6 to 8 | 6 to 8 |
| Decision-point dataset, priors and context flags | 8 to 10 | 8 to 10 |
| Finigan-style pulled versus not-pulled comparison | 8 to 10 | 0 |
| Validation: baselines and planted-effect test | 4 to 6 | 2 to 3 (baselines only) |
| Blue Jays case study analysis | 5 to 7 | 5 to 7 |
| Write-up and graphics | 10 to 12 | 8 to 10 |
| Publish and launch package | 3 to 4 | 3 to 4 |
| **Total** | **52 to 67** | **40 to 52** |

The smaller version publishes a reproduction plus the Blue Jays case study, and says plainly that the pulled versus not-pulled comparison is left for a later edition. Its claim is smaller, not weaker.

**Checkpoint at hour 15: pipeline and reproduction.** The daily Savant pull runs with caching, pitcher changes and pitch counts match Retrosheet, and the 2017 results from Brill, Deshpande and Wyner are reproduced: about 13.4 wOBA points from the first to the second time through the order (95% interval 7.8 to 19.0) and about 12.5 from the second to the third (6.0 to 18.7). The reproduction passes if the estimates land inside those intervals. Past roughly 22 hours without it, switch to the smaller version.

**Gate 1: model validated.** Every success criterion in the research questions section is met on the held-out 2024 and 2025 seasons: the model beats the baselines, the calibration slope is between 0.9 and 1.1, and the model card is written. Split-half repeatability is reported alongside but does not block. Pass marks are paired and relative, because plate-appearance models barely beat base rates (Brill, Deshpande and Wyner's cross-entropy was 1.035 against 1.042 for base rates). The smaller version is judged on the baseline comparison and calibration only. If the gate isn't met, publish the finding as it is (a null result is a result) or rescope. No report is built on a model that failed.

**Gate 2: reader feedback.** Share a draft of the Blue Jays case study (the 2026 deep dive, the 2025 spotlight, a few guess-then-reveal decisions and the league chart) with Blue Jays fans and baseball-minded friends. There is no pass mark: collect what confused people, fix it, then publish.

**After Gate 2.** Publish the Blue Jays case study with the model card, the code and the Retrosheet notice. Later seasons are optional: freeze the model and methods before looking at new data, so each new season is a true out-of-sample test. Single-game scorecards are an optional later layer from the same model. A live feed is not planned; it would need both gates and a clean terms check first.

**Steering.** Review at each checkpoint and pick a path.

| Checkpoint | Hours spent | If on track | If behind |
| --- | --- | --- | --- |
| Pipeline and reproduction | 15 | Continue with the full version | Past 22 hours, switch to the smaller version |
| Dataset built, comparison started | 35 | Finigan-style comparison is running; continue | If it isn't running, drop it and keep the baselines |
| Gate 1 | 45 | Start the write-up | If it fails, publish the null result or rescope |
| Hard stop | 65 | Publish what passed | Publish what passed; no extra hours |

Release is not tied to Opening Day. The lockout makes that date uncertain, and an earlier release frees time for the pick'em game and the AZ-900.

## References

1. Finigan, Mills and Stone. "Pulling Starters." MIT Sloan Sports Analytics Conference research paper, 2018. [Link](https://www.sloansportsconference.com/research-papers/pulling-starters)
2. Brill, R. S., Deshpande, S. K. and Wyner, A. J. "A Bayesian analysis of the time through the order penalty in baseball." Journal of Quantitative Analysis in Sports 19(4), 2023, pp. 245 to 262. [DOI](https://doi.org/10.1515/jqas-2022-0116). Code and data: [GitHub snoopryan123/TTO\_](https://github.com/snoopryan123/TTO_) (license not yet checked).
3. Ganeshapillai, G. and Guttag, J. "A Data-driven Method for In-game Decision Making in MLB: When to Pull a Starting Pitcher." KDD '13, Chicago, August 2013, pp. 973 to 979.
4. Morey, L. C. and Cohen, M. A. "Bias in the log5 estimation of outcome of batter/pitcher matchups, and an alternative." Journal of Sports Analytics 1, 2015, pp. 65 to 76. [Link](https://content.iospress.com/articles/journal-of-sports-analytics/jsa0005)
5. Willie and Salmon. "Bullpen Strategies for Major League Baseball." MIT Sloan Sports Analytics Conference research papers competition, 2017.
6. Tango, T., Lichtman, M. and Dolphin, A. "The Book: Playing the Percentages in Baseball." 2007. Cited by Brill et al. for the times-through-the-order penalty.
