# LinkedIn post (draft for Athavan)

Attach `docs/images/league-chart.png`.

---

Every baseball fan has yelled at the TV about a manager pulling his starter too early, or too late.

So I tested it: which MLB teams really have a quick hook?

I compared about 47,000 starts from 2015 to 2025 with what the average manager would have done in the same spot: same pitch count, score, inning, hitters due up and bullpen.

What I found:

⚾ Nine of 30 teams stand out. By chance alone, it would be one or two.
⚾ The Rays and Dodgers are the quickest, by about one batter a start.
⚾ The White Sox and Nationals leave starters in longest.
⚾ My Blue Jays? Almost exactly average. So much for my yelling.

The part I learned the most from was what didn't work.

My first idea was to say who was right and who was wrong. When I tested it on simulated seasons with known answers, it mostly measured how good a team's roster was, not what its manager did. So I dropped it.

My prediction model also missed one of the two pass marks I set before looking at the results. It beat the simple rules of thumb on seasons it had never seen, but it was too confident. I'm reporting that instead of moving the goalposts.

So the chart shows who is different, not who is right.

I built it with Claude Code. I set the questions and the rules, and it wrote the code.

Which team did you expect at the top?

Data: Retrosheet. "The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org."

#Baseball #DataAnalytics #BlueJays
