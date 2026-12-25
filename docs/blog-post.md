# Blog post (draft for Athavan)

For athavan.gg, suggested address `/pull-timing`. Lines in [brackets] are for you to fill in.

---

# Do the Blue Jays really pull their starters too early?

Your starting pitcher has thrown 115 pitches. Do you pull him?

The Blue Jays didn't. On July 8, Dylan Cease was three outs away from a no-hitter, so he went back out for the 9th. He gave up a single and left at 118 pitches.

Most of these decisions aren't so cut and dry. Go online during or after any baseball game and you'll find people complaining that the manager pulled his starter too early, or left him in too long. Often analytics gets the blame.

[One or two sentences: a pull you remember being angry about.]

I'm a Jays fan, so I wanted to check. Are the Jays any different from everyone else?

## What I compared
I took about 47,000 MLB starts from 2015 to 2025. For each batter, I estimated how likely the average manager was to make a change, given the pitch count, score, inning, runners, hitters due up and bullpen. Then I compared that with when the starter really came out.

If a team's starters keep facing fewer batters than expected, that team has a quick hook.

## The Jays are average
[League chart]

Over those 11 seasons, Jays starters faced almost exactly as many batters as the average manager would have allowed. 2026 looks the same.

Nine of the 30 teams do stand out. By chance alone, it would be one or two. The Rays and Dodgers pull their starters soonest, by about one batter a start. The White Sox and Nationals leave theirs in longest.

## But what about all the blown leads?
This is the fair question. The chart shows when starters came out, not what happened next. So I counted that too.

| When the starter left with a lead, 2015 to 2025 | League | Blue Jays |
| --- | --- | --- |
| Times it happened | 21,374 | 722 |
| The lead was later lost | 25% | 23% |
| The team lost the game | 16% | 15% |

So one time in four, the lead got away after the starter left. That's a lot of games to be angry about.

But leaving him in isn't safe either. I matched each pull with similar moments where the starter stayed in: same inning, lead, outs, runners, pitch count range and runs allowed. The lead got away 33% of the time either way.

That doesn't prove the pulls were right. Managers tend to leave in the pitchers they trust, and I can't fully account for that. But a blown lead on its own doesn't show the pull was a bad call.

## What happened right after the Jays made the change
I also looked at the rest of the inning after every Jays pitching change from 2015 to 2025.

| After the starter left | Blue Jays | League |
| --- | --- | --- |
| Runner in scoring position, and the reliever got out of it with no more runs | 59% | 56% |
| Runners on, and the starter was charged with at least one more earned run | 32% | 34% |
| Reliever started a fresh inning and went 1-2-3 | 34% | 33% |

Jays relievers added 236 earned runs to their starters' lines over 11 seasons. That sounds like a lot, but it's slightly fewer per chance than the rest of the league, and close enough to call it average.

## Back to Cease
With a 10-0 lead, the game wasn't really at risk. The average manager would have taken him out about five batters sooner. Whether a shot at history is worth the extra pitches is a question for people, not a model.

[Your view: would you have sent him out?]

## What didn't work
**I couldn't say who was right.** I tried to price each decision in runs. When I tested that on simulated seasons with known answers, it mostly picked up which teams had better rosters. I dropped the ranking.

**My model missed one of its targets.** I set the targets before looking at the results. On two seasons it had never seen, it beat simple rules like "pull him at 100 pitches", but its predictions were too confident. The team chart doesn't use that part of the model.

**I didn't test whether analytics is to blame.** I can see when a pitcher came out, not why.

## How I built it
I built it with Claude Code. I set the questions and the rules, and it wrote the code. [Link to the code, if you publish it.]

This is independent analysis, not an MLB product.

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
