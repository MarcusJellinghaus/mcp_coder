# Watcher list mode

These are the epic-mode (`--epic`) and list-mode (`--issues`) rules of `tools/jenkins_watch.sh` in the mcp-coder repository. `/jenkins_watch`'s result table covers only one issue or all builds; its watcher mechanics (run folder, n, Monitor, reading the output) apply unchanged. "Notes" and "Exit codes" apply to both modes.

## Epic mode

- `--epic <epic>`: the watcher derives the watched sub-issues (bot step or `status-10`) from the epic's sub-issues itself; entries join and leave without a restart. `--issues` adds other-repo children. Entries of the epic's repo are named bare `N`, `--issues` entries as passed.
- A per-entry result doesn't end the watch: it prints `EVENT: <name> <entry>[ <detail>]; listed HH:MM:SS`, once per entry state (label and newest build).

| `EVENT:` | Action |
|---|---|
| `your-turn <entry>[ <detail>]` | As the matching `your-turn` row in "Results", without a restart |
| `done <entry>`, `done <entry> merged #<pr> into <base>` | As the matching `done` row in "Results", without a restart |
| `stuck <entry>` | As `RESULT: stuck`, without a restart |
| `problem <entry>` | As `RESULT: problem`, without a restart |
| `stalled <entry>` | As `RESULT: stalled`, without a restart; every stalled build gets its own event |
| `unresolved <entry>` | As `RESULT: unresolved`, without a restart |
| `waiting <entry> <label> (<reason>; running builds: epic E, executor job X)` | The entry waited `--idle` minutes at a pickup label. E or X above 0 → one line (capacity, not a fault). With `coordinator.executor_capacity` set (C, `SKILL.md` "Start"), that line reads `waiting <entry> … (executor job X of C)`; unset, it has no `of C`. Both 0 → stop and report with the reason (`SKILL.md`, "Stops that need the user", waiting pickup label). Replaces the "same pickup label ending `idle` twice" rule in epic mode |
| `heartbeat <entry>` | A build runs longer than `--report` minutes → one line |

- Only `RESULT: done <epic>` (the epic closed, or every candidate closed or at `status-99:merged`) and `RESULT: jenkins-error` end the watch; exit codes as in "Exit codes". Epic mode prints no `idle`, `heartbeat` or `unwatched` result.
- `note: epic #N: no sub-issues found …` → report; the watch keeps running. The variant naming missing `sub_issues` / `parent` fields → the watcher's env needs a newer mcp-workspace; stop.
- An entry's `unwatched` is the per-entry `note:` only (see "Notes").

## Watch list

- The open sub-issues at a bot step or at `status-10`. Entries are `N` or `owner/repo#N`, comma-separated.
- The watch ends at the first entry's result. Restart the watcher with the list rebuilt from the status table (open sub-issues at a bot step or `status-10`), including the entry just acted on.
- `status-10` never times out in list mode; the watcher checks its PR on each read and ends the watch when the PR merges, closes, or can't be found.
- Empty list (only human steps): don't start the watcher. Only a user message or a restart of `/epic_run` triggers the re-read.

## Results

Per-entry results name the entries as passed: `RESULT: <name> <entries>[ <detail>]; listed HH:MM:SS`. `heartbeat`, `idle` and `jenkins-error` name none.

| `RESULT:` | Meaning | Action |
|---|---|---|
| `your-turn <entries>` | The next step is a human's | As `SKILL.md` "Per sub-issue": run the step, or stop where "Stops that need the user" says so (`status-04`, `status-07`, failure labels, unless the hand-off is clear-cut) |
| `your-turn <entry> status-10:pr-created (no open PR)` | No open PR on two reads, e.g. merged before or between runs | Merged-PR lookup (`SKILL.md`): merged → as `done … merged`; not found → ask |
| `your-turn <entry> status-10:pr-created (PR #N closed)` | The PR closed without a merge | Stop and ask |
| `your-turn <entry> status-10:pr-created (PR lookup ambiguous)` | Several branches or open PRs for the issue | Stop and ask |
| `done <entries>` | Closed, or a merged label | After-merge handling |
| `done <entry> merged #<pr> into <base>` | The entry's PR merged | After-merge handling for `<base>`; issue still open (non-default base, or no `Closes #N`) → set `status-99:merged` through `epic-run-operator` (`status`, `from_status="status-10:pr-created"`, `reference_name` for another repo's issue); ignored when the session's own `merge-pr` already merged that PR (`SKILL.md`, Merging) |
| `stuck <entries>` | A bot label disagrees with its builds (reason in parentheses, before `; listed`); an entry without a section: unchanged for 10 min, no reason | Stop (`SKILL.md`, "Stops that need the user") |
| `problem <entries>` | A build ended failure, unstable or aborted | Failure handling |
| `stalled <entries>` | A running build's log stopped growing | Failure handling |
| `unresolved <entries>` | The newest build in the `--since` window failed | Diagnose each named entry |
| `unwatched <entries>` | Every entry has no coordinator section and is not in the issue cache (a single such entry gets the `not watched` note instead, see "Notes") | Stop and ask |
| `jenkins-error` | Jenkins failed every poll for 5 min | Report; suggest `mcp-coder verify` |
| `idle` | No build ran for `--idle` minutes; a waiting pickup entry (`<entry> waiting: …` line) does not hold the watch | Re-read the entries' labels: a bot label → restart; otherwise act. The same entry at the same pickup label on two `idle` endings in a row → stop (`SKILL.md`, "Stops that need the user", waiting pickup label) instead of restarting. A list of only `status-10` entries can still end `idle` (GitHub reads failing) → restart |
| `heartbeat` | A build still runs, log growing | One line; restart |

## Notes

An entry whose repo has no `[coordinator.repos.*]` section is watched through its GitHub labels only; a repo with a section through builds and labels.

| `note:` | Action |
|---|---|
| `<entry>: no [coordinator.repos.*] section for owner/repo; watching its GitHub labels only` | Expected, no action |
| `no GitHub token: …` | No entry gets a GitHub read, so `closed` is never seen → report, stop |
| `<entry>: no [coordinator.repos.*] section and not in the issue cache; not watched` | It would never get a result → stop and ask |
| `<entry>: not in the issue cache; watching its build logs only` | Report. Its label changes are no longer seen → re-read that issue's labels on each event |
| Any other `note:` | Report, continue |

## Exit codes

| Exit | Action |
|---|---|
| `2` with `--output … exists` | Pick a new n (as `/jenkins_watch` step 1.5); not a stop |
| Other `2`: bad entry, a bare `N` that can't be resolved, `--repo` naming no valid section, no GitHub token and no entry with a section, `--issues` with no entry | Report, stop |
| `3` with `RESULT: jenkins-error` | As that result |
| `3` without `RESULT:`: Jenkins not configured (also when no entry has a section), or a Jenkins error on the first listing | Report; suggest `mcp-coder verify` |
| `1` without `RESULT:` | Report the background task output, stop |

Entry-setup errors come before the output file is opened: stderr only, no `watch_<n>.out` → read the background task output, as `/jenkins_watch` step 2.

## `--since`

Restart with `--since <listed>` from the ended run's `RESULT:` line. No `; listed` suffix (no Jenkins listing ran) → restart without `--since`. `listed` is whole-second, so a build ending in the same second can come back as `unresolved`: at worst a duplicate analysis, never a missed failure. `--since HH:MM:SS` means the latest past occurrence of that time (last 24 h) → after a pause of more than about 23 h, restart without `--since` and with `--watch-only`.

## `--watch-only`

First start and resume (no `--since`): use `--watch-only`. Without it, the start check re-reports a handled failure whose retry build hasn't started as `problem`, or acts on a stale log label. The status table rebuilt from GitHub covers the human-step labels.

Restarts after the manager's own status writes use `--since <listed>`. `--watch-only` is optional there: it only delays a human label by about 2 min. The two flags combine.
