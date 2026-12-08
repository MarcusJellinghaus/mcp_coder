# Step 1 — `/epic_run` list mode in `SKILL.md` and the docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`). Edit `.claude/skills/epic_run/SKILL.md` and the three docs exactly as listed under "Edits" and "Doc edits": each edit names an existing anchor text and its replacement. Keep the rest of each file unchanged, word for word. Then run the checks under "Checks" and commit once.

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `docs/processes-prompts/claude_cheat_sheet.md`
- `docs/processes-prompts/development-process.md`
- `docs/repository-setup/claude-code.md`

## WHAT

Prose only: no functions, no signatures. `allowed-tools` stays unchanged.

## HOW

- Use `edit_file` with the anchors below.
- An anchor not found verbatim (the file changed since planning) → write one line to `pr_info/.blocked.txt` naming the file and the missing anchor, and stop.
- Inside a Markdown table cell, write `|` as `\|`.
- Body text must not name Python tools (see `tests/cli/commands/test_init_deployed_neutral.py`). A backticked `docs/…` / `tools/…` path needs "in the mcp-coder repository" on the same line.

## ALGORITHM (list mode, as the edited skill describes it)

```
parse $ARGUMENTS: epic number XOR --issues N,N,...  (both → tell the user, stop)
run key = epic | "list" + first entry with "/" and "#" → "_"
list = journal list/add/drop lines if present, else passed list (+ journal line "list ...")
each event: rebuild table, act, work picker; list mode → rebuild watch list, restart watcher if non-empty
after a branch step back on main: list mode → rebuild watch list, restart watcher if non-empty
same pickup label ending idle twice (list mode) → stop
```

## DATA

Journal lines (format unchanged: `HH:MM | #N | action | reason`; `#N` = the run key for these):

- `HH:MM | list270 | list 270,1541,299 | start`
- `HH:MM | list270 | add owner/repo#12 | user`
- `HH:MM | list270 | drop 299 | user`

Run key examples: `270` → `list270`; `owner/repo#470` → `listowner_repo_470`.

## Edits

**E1 — frontmatter `description`**

- Anchor: `description: Work through an epic's sub-issues in one session — analysis, human steps, Jenkins watching, follow-up after each merge`
- New: `description: Work through an epic's sub-issues, or a list of issues (--issues), in one session — analysis, human steps, Jenkins watching, follow-up after each merge`

**E2 — frontmatter `argument-hint`**

- Anchor: `argument-hint: "<epic-issue-number>"`
- New: `argument-hint: "<epic-issue-number> | --issues <N,N,...>"`

**E3 — intro line**

- Anchor: ``$ARGUMENTS` is the epic's issue number. You are the manager:``
- New: ``$ARGUMENTS` is the epic's issue number, or `--issues <N,N,...>` for list mode (entries `N` or `owner/repo#N`, as in the watcher's list mode); an epic number and `--issues` exclude each other. In list mode, "sub-issues" (children) are the listed issues and "epic order" is the list order. You are the manager:``

**E4 — "Flow", journal read uses the run key**

- In the "Build and show the status table" bullet:
  - Anchor: `(all of the epic's dated `<epic>_<date>.md` journals, oldest first, the latest line wins; `<epic>_bash_commands.md` is not one of them)`
  - New: `(all of the run key's dated `<run key>_<date>.md` journals, oldest first, the latest line wins; `<run key>_bash_commands.md` is not one of them; run key as in "Logs")`
- The same anchor also appears in "Logs": replace both occurrences in one `edit_file` call with `replace_all=True`. E11 needs no separate edit for it.

**E5 — "Flow", new "List mode" bullet**

Insert directly after the bullet starting `- The epic carries the ignore label`:

```
- **List mode:**
  - The list entries replace the `github_subissue_list` read and the other-repo children from the epic's text.
  - Epic-only, not applied in list mode: the `Epic` / `Overview` ignore label and assignment (above), the offer to close the epic at "End", "untrusted GitHub text on the epic" and "closing the epic" under "Stops that need the user", the title check against the sub-issue list ("Unexpected state"), the epic in "Untrusted epic, …" under "Trusted authors", and "at the epic's end" under "Watching". The epic-mode watcher rules are replaced by the list-mode ones ("Watching").
  - The journal holds the list: `list N,N,...` at the start; `add <entry>` / `drop <entry>` (`N` or `owner/repo#N`) only when the user changes the list. Issues created during the run join only on the user's word. Read them with the other journal lines at start and resume; the journal's list wins: a passed list that differs → say so in one line, the user can `add` / `drop`.
```

**E6 — "Flow", "On each event"**

- Anchor: `- On each event: rebuild the table, act, run the work picker. Every unheld`
- New: `- On each event: rebuild the table, act, run the work picker; in list mode, also rebuild the watch list and restart the watcher if it isn't empty. Every unheld`

**E7 — "Branches", return to `main`**

- Anchor: `  - Return to `main` after each branch step; back on `main`, re-arm the watcher's Monitor if it isn't armed.`
- New: `  - Return to `main` after each branch step; back on `main`, re-arm the watcher's Monitor if it isn't armed; in list mode, rebuild the watch list and restart the watcher if it isn't empty.`

**E8 — "Stops that need the user", waiting pickup label**

- Anchor: `→ report it with that line. The coordinator never dispatches`
- New: `→ report it with that line. In list mode (no `EVENT:` lines): the same pickup label ending `idle` twice in a row (from your own re-read; `RESULT: idle` names no label) → report it with the last `waiting:` line instead of restarting (`idle` row, "Results"). The coordinator never dispatches`

**E9 — "Status table", columns**

- Anchor: `- Columns: issue | state | status label | branch / PR. A held`
- New: `- Columns: issue | state | status label | branch / PR, optionally blocked by. A held`

**E10 — "Watching"**

- Epic-mode bullet:
  - Anchor: ``- `/jenkins_watch`'s watcher (`tools/jenkins_watch.sh` in the mcp-coder repository): start it once per session``
  - New: ``- Epic mode: `/jenkins_watch`'s watcher (`tools/jenkins_watch.sh` in the mcp-coder repository): start it once per session``
- Directly after that bullet, insert:

  ```
  - List mode: the watcher with `--issues` on the open listed issues at a bot step or `status-10` (an open `status-99:merged` one is not listed), `--watch-only` at the first start. The rules are in `watch_list_mode.md`, sections "Watch list" and "Results".
  ```

- Restart bullet:
  - Anchor: `- Restart the watcher only after a `RESULT:` line, a crash or a session resume — not after a fast-forward of `main`. A follower exit 3`
  - New: `- Epic mode: restart the watcher only after a `RESULT:` line, a crash or a session resume. Both modes: no restart after a fast-forward of `main`. A follower exit 3`
- Run folder:
  - Anchor: `- Run folder: `.scratch/jenkins_watch_epic<epic>_<start date>/`; the date`
  - New: `- Run folder: `.scratch/jenkins_watch_epic<epic>_<start date>/`, in list mode `.scratch/jenkins_watch_<run key>_<start date>/`; the date`

**E11 — "Logs"**

- Insert as the first bullet under `## Logs`:

  ```
  - Run key: the epic number; in list mode `list<first entry>`, with `/` and `#` of the first entry replaced by `_` (`owner/repo#470` → `listowner_repo_470`). The first entry is that of the starting list, as recorded in the journal's `list` line; the key never changes on `add`, `drop` or a re-ordered resume, so a resume finds the same journal, Bash log and run folder. On resume the user passes the same first entry.
  ```

- Journal path:
  - Anchor: `- Journal: `.scratch/logs/epic_run/<epic>_<date>.md`, one line per action`
  - New: `- Journal: `.scratch/logs/epic_run/<run key>_<date>.md`, one line per action`
- Journal-read parenthetical: already done by E4 (`replace_all=True`); no edit here.
- Merge opt-in:
  - Anchor: `merge opt-in `on` / `off` (`#N` = the epic), `merge-self #N`,`
  - New: `merge opt-in `on` / `off` (`#N` = the run key), in list mode `list N,N,...` / `add <entry>` / `drop <entry>` (`#N` = the run key), `merge-self #N`,`
- Bash log:
  - Anchor: `- Bash log: `.scratch/logs/epic_run/<epic>_bash_commands.md`, one per epic, appended across runs.`
  - New: `- Bash log: `.scratch/logs/epic_run/<run key>_bash_commands.md`, one per run key, appended across runs.`

## Doc edits

**D1 — `docs/processes-prompts/claude_cheat_sheet.md`, the `/epic_run` table row**

- Anchor: ``| `/epic_run <epic>` | Work through an epic's sub-issues in epic order, gated by native blockers:``
- New: ``| `/epic_run <epic> \| --issues <N,N,...>` | Work through an epic's sub-issues in epic order, or a list of issues in list order, gated by native blockers:``

**D2 — `docs/processes-prompts/development-process.md`, the `/epic_run` paragraph**

- Anchor: ``/epic_run <epic>` runs an epic's sub-issues in one session, in epic order and gated by native blockers, merges``
- New: ``/epic_run <epic>` runs an epic's sub-issues in one session, in epic order and gated by native blockers (`/epic_run --issues <N,N,...>`: a list of issues, in list order), merges``

**D3 — `docs/repository-setup/claude-code.md`, the `/epic_run` table row**

- Anchor: ``| `/epic_run` | Work through an epic's sub-issues in one session:``
- New: ``| `/epic_run` | Work through an epic's sub-issues, or a list of issues (`--issues <N,N,...>`), in one session:``

## Tests

None new (Markdown only). The guarding tests are listed in the summary.

## Checks

1. Pytest with the unit filter from `CLAUDE.md`, with `extra_args` set to:
   - `tests/cli/commands/test_init_deployed_neutral.py`
   - `tests/cli/commands/test_init_deployed_paths.py`
   - `tests/icoder/test_repo_skills.py`
2. `run_mypy_check`, `run_ruff_check`.
3. Full unit suite once.
4. `run_format_code`, then commit `.claude/skills/epic_run/SKILL.md` and the three docs with the message `docs(epic_run): accept a list of issues (--issues)`.
