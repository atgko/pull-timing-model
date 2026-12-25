# Freeze: what is fixed before any real result is seen

**Status: agreed by Athavan on 2026-12-23, before any real result was seen.** Nothing below changes for this edition.

## Fixed
- **Model:** starter and reliever models fitted on 2015 to 2022, with the inputs in the [model card](model-card.md).
- **Settings:** bullpen cost 0.02 runs, up to 6 batters past the exit, three-batter window.
- **Left out of team averages:** openers, bullpen days, likely injuries, ejections, suspended games, extra innings and late no-hit bids. No-hit bids are listed on their own.
- **Teams:** the A's count as one team before and after leaving Oakland.
- **Gate 1:** run once on 2024 and 2025 together. It passes if the model beats all three pull rules with a 95% interval clear of zero and the slope is between 0.9 and 1.1. A miss is published.

## What counts as a result
1. **A team is called early or late only if its 2015 to 2025 range excludes the league average.** Being just outside is called close.
2. **Expect about one or two false alarms** among 30 teams, and say so next to the chart.
3. **The Blue Jays are reported whatever they show,** 2026 beside 2015 to 2025.
4. **Runs lost is a supporting line,** never a ranking.
5. **If five or fewer teams stand out,** the story is that managers are more alike than fans think. That is a result, and it gets published.
6. **If Gate 1 is missed,** the exits result still stands, because it does not use the outcome model's pull point. Runs lost is then shown only with that warning.

## What Gate 1 is likely to say
On 2023 the model beats every pull rule but its slope is 0.81, which would miss. In four earlier seasons the slope was 0.96. So the slope is the likeliest reason for a miss.

## Order
1. `uv run pull-timing-gate --run-once` scores 2024 and 2025, saves the result and refuses to run again.
2. `uv run pull-timing-report` calculates every team. It refuses to run before step 1.

Both were rehearsed: the gate on 2023, and the report on 2022 starts with made-up exits. Those exits always came before the real one, so they carried a trace of real outing lengths. Only a count of flagged teams was ever shown (3 and 5 of 30), with no team or direction, and that count has been removed.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
