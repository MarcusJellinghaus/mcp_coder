# Step 7 — Skills and docs

## LLM prompt

Read `pr_info/steps/summary.md` (design), this file and the issue's Scope 6 (#1643, via
`github_issue_view`). Implement step 7 only: edit the skill and doc files below. No code changes.
Skill text must stay deploy-neutral: a `tools/…` path needs "in the mcp-coder repository" on the same
line. Then run the full check set once: mypy, ruff, pytest (`extra_args=["-n", "auto"]`),
lint-imports, tach, pylint and `check_file_size`. Format and make one commit.

Precondition: each bullet quoted below exists in `.claude/skills/epic_run/SKILL.md`. If one is missing
(the text on the branch differs from `main`), write one line to `pr_info/.blocked.txt` naming the
missing bullet and stop.

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`
- `docs/repository-setup/internal.md` (the `tools/jenkins_watch.py` row)

## WHAT — `.claude/skills/epic_run/SKILL.md`

- **Watching**, first bullet (`--issues` on the unfinished sub-issues … "The list-mode rules are in
  `watch_list_mode.md`") → start the watcher once per session with `--epic <epic>` (plus `--issues` for
  other-repo children), `--watch-only` at the first start; the rules are in `watch_list_mode.md`, section
  "Epic mode". Restart it only after a `RESULT:` line, a crash or a session resume — not after a
  fast-forward of `main`. A follower exit 3 or a Monitor expiry → re-arm the Monitor, never a watcher
  restart. Resume: `--since <listed>` from the last `EVENT:` or `RESULT:` line if under ~23 h old
  (combinable with `--watch-only`), else `--watch-only` alone.
- **Watching**: keep "Restart the watcher and re-arm its Monitor only from `main`".
- **Watching**: "Human steps outside the list are re-read …" → sub-issues at a human step are re-read on
  each event and at each watcher start.
- **Watching**: new bullet — an event's details (the `log:` scan lines in the growing `watch_<n>.out`)
  are found with `search_files` on that file or a `read_file` line range, never a full read.
- **Watching**: new bullet — act on each `EVENT:` line as on a per-entry `RESULT:` row.
- **Status table › Event**: an `EVENT:` line counts as an event (rebuild the table), except `heartbeat`
  and a capacity `waiting` → one short line, no tool calls. An `EVENT: your-turn` keeps its `next:`
  line just before it.
- **Flow**: drop "restart the watcher if the list isn't empty"; "an empty watch list" → "no sub-issue at a
  bot step or `status-10` in the status table".
- **Stops › Nothing left to run**: "an empty watch list" → the same status-table test.
- **Per sub-issue › Branches**: "Return to `main` after each branch step, then restart the watcher" →
  back on `main` → re-arm the Monitor if it isn't armed.
- **Per sub-issue › Updating the base branch**: drop "Restart the watcher after updating".
- **Stops › `stuck`** (reason from the `RESULT:` line) and **Stops › A failure that isn't transient or
  clear-cut** (`RESULT: problem`): also name the `EVENT:` lines.
- **Stops › Waiting pickup label**: drop the idle-twice rule; point to the `waiting` rule in
  `watch_list_mode.md` "Epic mode".
- **Merging**: "Watcher restarts (`TaskStop` of watcher and Monitor) never stop a running `merge-pr` task"
  stays valid; no other change.

## WHAT — `.claude/skills/epic_run/watch_list_mode.md`

New section **"Epic mode"** (before "Watch list"; the list-mode rules stay unchanged):
- `--epic <epic>`: the watcher derives the watched sub-issues (bot step or `status-10`) from the epic's
  sub-issues; `--issues` adds other-repo children. Entries of the epic's repo are named bare `N`,
  `--issues` entries as passed.
- `EVENT: <name> <entry>[ <detail>]; listed HH:MM:SS` table: `your-turn`, `done` (incl.
  `done <entry> merged #<pr> into <base>`), `stuck`, `problem`, `stalled`, `unresolved` → the same
  actions as the matching `RESULT:` rows, without a restart; `heartbeat` → one line.
- `waiting <entry> <label> (<reason>; running builds: epic E, executor job X)`: E or X above 0 → one
  line (capacity, not a fault); both 0 → stop and report with the reason. Replaces the "same pickup label
  ending `idle` twice" rule in epic mode.
- `RESULT: done <epic>` (the epic closed, or every candidate closed / at `status-99:merged`) and
  `RESULT: jenkins-error` end the watch; exit codes as in "Exit codes".
- `note: epic #N: no sub-issues found …` → report; the variant naming missing `sub_issues` / `parent`
  fields → the watcher's env needs a newer mcp-workspace; stop.
- An entry's `unwatched` is the per-entry `note:` only (see "Notes").

## WHAT — `docs/repository-setup/internal.md`

In the `tools/jenkins_watch.py` row add: `--epic N` (epic mode: watched set derived from the epic's
sub-issues plus `--issues`; one `EVENT:` line per issue result, `waiting` / `heartbeat` events; ends at
`RESULT: done <epic>` or `jenkins-error`; helper module `mcp_coder.jenkins_tools.watch_epic`).

## DATA

No code; checks must pass with all earlier steps in place.
