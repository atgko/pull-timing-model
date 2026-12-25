# Terms log

Each source's terms as read, when they were read, and what the project does about them. This is a risk record, not legal advice.

## MLB Digital Properties (Baseball Savant)

- **Read:** 2026-12-22, [MLB Terms of Use](https://www.mlb.com/official-information/terms-of-use), marked last updated March 11, 2025.
- **Automation:** the list of prohibited conduct includes "use automated scripts to collect information from or otherwise interact with the MLB Digital Properties".
- **Use:** limited to personal, non-commercial use. Reproducing, distributing or making derivative works needs written permission.
- **Scope:** the terms do not name Savant. "MLB Digital Properties" is defined to include materials on other MLB-controlled products and services, so they plausibly apply.
- **Robots file:** `baseballsavant.mlb.com/robots.txt` has an empty `Disallow`, so it blocks nothing. That does not override the terms.
- **Decision:** on 2026-12-22 Athavan accepted the risk and approved pulling one test day and then the 2017 season, without waiting for MLB's permission. Later the same day he also approved the full 2023 and 2026 seasons. Any other season, including the Blue Jays' 2025 games, needs a separate go-ahead.
- **What the project does:** requests one day at a time with a pause of at least 5 seconds, caches each day so it is fetched once, and stops if refused. Raw data stays private, the project is non-commercial, and Savant is credited.

## Retrosheet

- **Read:** 2026-12-22, [notice.txt](https://www.retrosheet.org/notice.txt).
- **Use:** recipients may make any use of the data, including commercial use.
- **Condition:** this statement must appear prominently in anything that passes on the data or is built from it:

  > The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

- **Robots file:** disallows `/boxesetc/` and `/gamelogs/`. The project uses neither.
- **What the project does:** downloads the season CSV archives from `/downloads/`, once each. Season files for 2012 through 2026 are listed. Also downloads the ejections list (`/ejections.zip`), once.

## Brill, Deshpande and Wyner repository

- **Read:** 2026-12-22, [snoopryan123/TTO_](https://github.com/snoopryan123/TTO_).
- **Code:** no license, so all rights are reserved. The project reads it to understand the method, copies none of it, and cites the paper.
- **Data:** `retro_final_PA_1990-2020d.csv` is compiled from Retrosheet, so the Retrosheet statement above applies. Downloaded from the repository's Git LFS storage. The Box copy blocks direct downloads and was not used.
- **What the project does:** keeps the file private and publishes only results.
