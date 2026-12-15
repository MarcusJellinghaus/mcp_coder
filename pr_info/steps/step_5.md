# Step 5 — Other docs name `mcp-coder watch` / `--follow`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only.
Steps 1–4 are done. Update the remaining docs so they name `mcp-coder watch` and
`mcp-coder watch --follow` as what the skills run, with the `tools/` launchers as the fallback
until #1878. Text only, no code. One commit.

## WHERE / WHAT

1. **`.claude/CLAUDE.md`**, section "Jenkins", the `/jenkins_watch` bullet: "runs
   `mcp-coder watch --output …` in the background; a Monitor on `mcp-coder watch --follow` reports
   each new build and status change in the chat; …" (rest of the bullet unchanged).

2. **`docs/hub/watch-contract.md`**:
   - Options table: add a row
     `| --follow FILE | new | Prints the event lines of a watch's --output FILE (the regexes below) as it grows, resuming from FILE.cursor; ends after RESULT: (0), FILE gone or stdout failed (1), parent gone or 35 min without a line (3). No engine, no other watch option (exit 2). utils/watch_follow.py (#1905) |`
     (backticks as in the other rows).
   - Paragraph after "Line formats" (currently "`tools/jenkins_watch_follow.py` prints the lines
     matching …"): `mcp-coder watch --follow` (`utils/watch_follow.py`) prints … — same regexes; add
     that a test in `tests/hub/core/watch/` keeps them matching the formatters.
   - "Exit codes" row 1: "(the command's own catch-all; `run_command` in `cli/pipeline.py` would
     return 2)".

3. **`docs/repository-setup/internal.md`**, rows `tools/jenkins_watch.py` and
   `tools/jenkins_watch_follow.py`: append to each "Fallback until #1878; the skills run
   `mcp-coder watch` / `mcp-coder watch --follow` (`mcp_coder.utils.watch_follow`)." Replace
   "used by `/jenkins_watch`" / "run by the Monitor tool in `/jenkins_watch`" accordingly
   (`--list` / `--inspect` still used by `/jenkins_watch`).

4. **`docs/repository-setup/claude-permissions/design-concept.md`**, Bash row of the
   `settings.local.json` table: add `mcp-coder watch:*` (added by the user after merge); keep
   `jenkins_watch.sh`, `jenkins_watch_follow.sh` (fallback until #1878).

5. **`docs/repository-setup/claude-permissions/tool-inventory.md`** (`.claude/settings.local.json`
   has exactly 6 Bash entries today: `mcp-coder gh-tool checkout-issue-branch:*` and five
   `tools/jenkins_*.sh:*`):
   - Allow-list table: replace the false `mcp-coder issue-timeline:*` L row by
     `| mcp-coder watch:* | L (added by the user after merge) | Jenkins read, GitHub issue reads; writes only its --output / --log-dir files and <file>.cursor | none | ✗ |`.
   - "Bash only as last resort" sentence: "6 entries in `settings.local.json`, plus
     `Bash(mcp-coder watch:*)` once the user adds it after merge" instead of "7 entries".
   - "Bash left" table: add a row `mcp-coder watch` (`--follow` included): why = watch builds and
     labels / follow its `--output` file for the Monitor, no MCP tool; pre-approved by
     `settings.local.json` (added by the user after merge) and the `jenkins_watch` / `epic_run`
     skills (`Bash(mcp-coder watch *)`). Mark the `tools/jenkins_watch.sh` and
     `tools/jenkins_watch_follow.sh` rows "fallback until #1878"; the `jenkins_watch_follow.sh` row's
     "Pre-approved by" becomes `settings.local.json` only (the skills dropped it).
   - `mcp-coder issue-timeline` row: "Pre-approved by" → "not pre-approved (prompts); not in
     `settings.local.json`".
   - Skill grants sentence: `epic_run` (`mcp-coder watch`, `jenkins_watch`, `config get`).
   - `mcp-coder config get *` row: "the skill uses `epic_run.*` and `coordinator.executor_capacity`"
     → "the skill uses `epic_run.*`" (step 4 dropped the capacity read).

6. **`docs/processes-prompts/claude_cheat_sheet.md`**, `/jenkins_watch` row:
   `/jenkins_watch [issue] [repo] [--since <minutes\|HH:MM>]` — add "repo: section name or
   `owner/repo`; omitted → from the git remote".

## Acceptance

- `search_files(pattern="jenkins_watch_follow", glob="**/*.md")`, ignoring hits under `pr_info/`
  (plan files, deleted later), hits only fallback / history mentions: internal.md,
  design-concept.md, tool-inventory.md and the fallback line of
  `.claude/skills/jenkins_watch/SKILL.md`. No hit in `.claude/CLAUDE.md`, `.claude/skills/epic_run/`
  (step 4) or watch-contract.md.
- `search_files(pattern="cli/main.py would return 2", glob="docs/hub/watch-contract.md")` → no hit.
