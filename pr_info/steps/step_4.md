# Step 4: `/epic_run` handles the PR results

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Text-only changes to `.claude/skills/epic_run/watch_list_mode.md` and
> `.claude/skills/epic_run/SKILL.md`. Run
> `tests/cli/commands/test_init_deployed_neutral.py` and
> `tests/cli/commands/test_init_deployed_paths.py`, plus the fast unit tests
> (`-n auto`). Format with `run_format_code`, then make exactly one commit. If either
> skill file is missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `.claude/skills/epic_run/watch_list_mode.md`
- `.claude/skills/epic_run/SKILL.md`

## WHAT

### `watch_list_mode.md`

- "Watch list": replace the bullet "`status-10` never times out in list mode." with:
  `status-10` never times out in list mode; the watcher checks its PR on each read and
  ends the watch when the PR merges, closes, or can't be found.
- "Results" table: replace the `done <entries>` row with two rows, and add three
  `your-turn` rows after the generic `your-turn` row:

| `RESULT:` | Meaning | Action |
|---|---|---|
| `done <entries>` | Closed, or a merged label | After-merge handling |
| `done <entry> merged #<pr> into <base>` | The entry's PR merged | After-merge handling for `<base>`; issue still open (non-default base, or no `Closes #N`) → set `status-99:merged` (`github_issue_set_status`, `from_status="status-10:pr-created"`, `reference_name` for another repo's issue) |
| `your-turn <entry> status-10:pr-created (no open PR)` | No open PR on two reads, e.g. merged before or between runs | Merged-PR lookup (`SKILL.md`): merged → as `done … merged`; not found → ask |
| `your-turn <entry> status-10:pr-created (PR #N closed)` | The PR closed without a merge | Stop and ask |
| `your-turn <entry> status-10:pr-created (PR lookup ambiguous)` | Several branches or open PRs for the issue | Stop and ask |

- Don't add a row for the `PR check failed` / `works again` lines: they fall under
  `SKILL.md`'s "all other Monitor lines".

### `SKILL.md`

- "Stops that need the user" → **Merge**: keep `Say "PR #N for #X is ready to merge".`
  Drop `For a non-default base, add: "say continue after merging"; then check the PR
  is merged before continuing.` The watcher now reports that merge.
- "Watching" → the `TaskStop` bullet: drop `, and after a "continue" for a
  non-default-base merge`.
- "Status table" → "Event", the `PR created` sub-bullet: drop the sentence `The base
  decides the non-default-base wording ("Stops that need the user").`
- "Writes without asking": add a bullet:
  `status-99:merged` on a sub-issue still open after a confirmed merge (`watch_list_mode.md`).
- **Finished sub-issues.** A sub-issue is finished when it is closed, or open at
  `status-99:merged`. Apply this wherever `/epic_run` picks the next issue, builds its
  status table, or decides the end:
  - "Flow" step 2: the active sub-issue is the first unfinished one in order.
  - "Flow" step 4: "all closed → End" → "all finished → End".
  - "Per sub-issue" → **End**: "all sub-issues closed" → "all sub-issues finished
    (closed, or open at `status-99:merged`)".
  - "Status table": add one line saying an open `status-99:merged` sub-issue is shown
    as finished and needs no step.
  - "Status table": the predecessor check ("closed → merged?") also accepts an open
    predecessor at `status-99:merged`.
  - "Watching": the watch list holds unfinished sub-issues only (an open
    `status-99:merged` one is not listed).

## HOW

- Plain Markdown edits in the existing style: short bullets, no `.py` file names, no
  Python tool names. A repo-specific path must say "in the mcp-coder repository" on
  the same line.

## ALGORITHM / DATA

None (text only).

## Checks

- `test_init_deployed_neutral.py` and `test_init_deployed_paths.py` pass.
- Search both files for `continue` to confirm no non-default-base "continue" wording
  is left.
