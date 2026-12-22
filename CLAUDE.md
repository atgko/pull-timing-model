# Pull-Timing Model

Code for the Pull-Timing Model: judges whether MLB managers pull starting pitchers too early or too late, reported as "batters early or late" with an uncertainty range.

## Source of truth: the Obsidian vault

Project notes and the spec live in the Obsidian vault "Athavan's Notes", not in this repo:

- Vault root: `C:\Users\athav\OneDrive\Documents\Athavan's Notes`
- PRD (formal spec): `Projects/Pull-Timing Model/Pull-Timing Model PRD.md`
- Project notes (why, decision trail, open questions, next steps): `Projects/Pull-Timing Model/MLB - Pitcher Pull Analysis.md`
- Dev log: `Projects/Pull-Timing Model/Dev Log/`
- Templates: `Templates/Dev Log Entry.md`
- Job search context: `Job Search/Job Search.md`

Read the PRD before any design or modeling decision. If the code needs to depart from the PRD, flag it and ask; do not silently diverge.

## Working with the vault

- At the end of each working session, add a note in `Dev Log/` named `YYYY-MM-DD.md` (append if it exists), following `Templates/Dev Log Entry.md`. Set `project: "[[MLB - Pitcher Pull Analysis]]"` in its properties.
- Record non-obvious decisions in the dev log entry with the reasoning, and link to the PRD with `[[Pull-Timing Model PRD]]`.
- When an open question or next step in the project note is resolved, tick its checkbox there. Do not rewrite the user's prose.
- Use Obsidian wikilinks (`[[Note Name]]`) and YAML properties in vault notes. Never put code, data or generated outputs in the vault.

## Repo conventions

- Raw and cached data go in `data/` (gitignored). Publish code and results, not raw data (see the data and terms section of the PRD).
- Keep a terms log and the Retrosheet notice as the PRD describes.
