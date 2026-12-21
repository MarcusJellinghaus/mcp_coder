# Step 1 — Contract and `/jenkins_watch` skill (docs only)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`. Only documentation changes: update `docs/hub/watch-contract.md` and `.claude/skills/jenkins_watch/SKILL.md` as listed. No code changes. One commit.

## WHERE

- `docs/hub/watch-contract.md` (large file: read it with `start_line` / `end_line` slices, edit with `edit_file`)
- `.claude/skills/jenkins_watch/SKILL.md`

## WHAT — `docs/hub/watch-contract.md`

### Options and fixed timers

- `--idle` row: epic mode's `EVENT: waiting` counts `--idle` from the wait start (WX-41), not from the label's first sighting.
- Fixed timers table, new row: `QUIET_LINE_AFTER` | 25 min | Epic mode: the quiet-period line after this long without a printed line; stays below the Monitor's 30 min and the follower's 35-min idle limit (`IDLE_LIMIT_SECONDS`).

### Line formats

- log-scan `label:` row: add "No line when `<from>` equals `<to>` (WX-42)".
- GitHub-read `label:` row: replace "A separate line from the log-scan line; unchanged" with "Not printed when the read equals the label the last log-scan `  label:` line announced; the read still counts as a label change (WX-42)".
- `PR created` row: also printed when the GitHub-read `label:` line before it is suppressed (WX-42).
- `waiting:` row: format `[HH:MM:SS] [<entry> ]waiting: <reason>[; Launch bot off: dispatch only by the scheduled job]; waiting since HH:MM`. Printed: a pickup label with nothing running or queued, once per change of its cause (the text without numbers: a queue depth or busy count alone prints nothing). `waiting since`: the wait start, the later of the label's first sighting and the end of the entry's newest finished build (WX-41).
- `EVENT:` row: `done` at most once per entry per watch run.
- New row `quiet line`: `[HH:MM:SS] still watching` | Epic mode: after `QUIET_LINE_AFTER` (25 min) without a printed line; no `EVENT:`, so `/epic_run` does not act on it (WX-40).
- `log:` scan block row: its `  label:` line also follows the "no line when from equals to" rule.

### Deliberate differences (next free IDs; check the "Old watcher" column against `jenkins_tools/watch*.py` and adjust its wording if it differs)

| ID | Old watcher | New watch | Why | Status |
|---|---|---|---|---|
| WX-40 | No line while nothing changes | Epic mode: `[HH:MM:SS] still watching` after 25 min (`QUIET_LINE_AFTER`) without a printed line; not an `EVENT:` line | Under a Monitor that expires every 30 min, "nothing happening" and "watcher dead" looked the same; a repeated `EVENT: waiting` would stop `/epic_run` | accepted |
| WX-41 | `waiting:` line once per change of its text; epic `EVENT: waiting` after `--idle` from the label's first sighting | `waiting:` line once per change of its cause (text without numbers), ending `; waiting since HH:MM`; the wait starts at the later of the label's first sighting and the end of the entry's newest finished build, also for `EVENT: waiting` | Queue depth alone flip-flopped the line; a label set during a long build fired `EVENT: waiting` as soon as the build ended | accepted |
| WX-42 | A label change shows as the log-scan `  label: A → B` line and again as the GitHub-read `label: B` line; `A → A` possible | No log-scan line when from equals to; a GitHub-read `label:` line equal to the label the last log-scan line announced is not printed (`PR created` still is) | Each label change printed once | accepted |

Items 6 (unnamed running build) and 7 (`done` once) change no line format: they get WC rows only.

### Scenarios

- Every WC row whose *Then* has `  label: A → B` followed by the GitHub-read `[HH:MM:SS] [<entry> ]label: B`: drop that GitHub-read line (keep `PR created`, `next:` and results). WC-71 is one; search the file for `  label: ` to find the others. Add WX-42 to their *Diff*.
- Every WC row with a `waiting:` line: append `; waiting since HH:MM`; add WX-41 to *Diff*.
- WC-75: "a new one only after the label changed and came back, or after a build of the entry ran".
- WC-76: add that a later queue-depth change (`queue: 1` → `queue: 2`) prints nothing.
- WC-74 and WC-84: add `[HH:MM:SS] still watching` after each 25 min without a line; WC-84's note: the quiet line is the only output while nothing changes. Add WX-40.
- New rows (next free numbers, in the table of their mode):
  - WC-96 (issue): an executor build `#9` with `LABEL` naming #43 runs, display name still `#9` → no `running` line; once the display name is `mcp_coder - #43 - implement - #9` → `running  #9  mcp_coder - #43 - implement - #9`. Diff –.
  - WC-97 (issue): the issue read shows `status-07:code-review` while build #7 runs; #7 ends `success`, its log label `status-07:code-review` → no `  label:` line. WX-42.
  - WC-98 (epic): 43's long build runs; the label turns to a pickup label during it; the build ends → no `EVENT: waiting` until `--idle` after the build's end. WX-41.
  - WC-99 (epic): `--issues` extra 77 (no sub-issue) closes → `EVENT: done 77 closed` once; a later `status-99:merged` on it gives no second `done`. Diff –.

## WHAT — `.claude/skills/jenkins_watch/SKILL.md`

- Notices table, "Monitor event" row: replace "A `  label: a → b` line and a timestamped `label:` line are one step, also across two notifications" with: a label change prints once — the log-scan `  label: a → b` line, or the timestamped `label:` line when the log did not announce it.
- Step 1 paragraph on `waiting:` lines ("prints a `waiting:` line once per change of the text …"): once per change of its cause (a queue depth or busy count alone prints nothing), ending `; waiting since HH:MM`.
- Step 1 "Defaults" paragraph: "The polls are cheap and print nothing unless something changed" → add: except in epic mode, which prints a `still watching` line after 25 min without a line (no `EVENT:`, nothing to act on).

## DATA

No code, no tests. Checks still pass unchanged.
