# Summary — #1968 watch: drive /epic_run (member set, decision events, run state, outage survival)

## Goal

`mcp-coder watch --epic N` does the epic run's bookkeeping; `/epic_run` only reacts to its events.
The watcher derives the member set, ranks the work, prints one `EVENT:` per decision, survives
Jenkins outages and keeps a run folder with `run.toml` (written by the skill) and `status.md`
(written by the watcher). Modes `--issue`, `--issues`, all builds, `/jenkins_watch` and `/epic_run`'s
list mode keep their behaviour; `jenkins_tools/watch*.py` stays untouched.

Contract: `docs/hub/watch-contract.md` (updated first, step 1). Every step references it.

## Architectural / design changes

1. **Epic mode never exits on a Jenkins outage.** `EpicWatch` overrides only the window branch of
   `WatchBase._jenkins_lines`: after `JENKINS_ERROR_WINDOW` it prints `jenkins-down: <error>` once
   (instead of `RESULT: jenkins-error`, exit 3) and `jenkins-back` once when Jenkins works again.
   The existing `Jenkins error: <error>` line at the outage start stays. The quiet line
   (`still watching`) also prints before the start gate opens, so the follower's 35-min idle
   limit never ends a watch whose Jenkins is down at start.
2. **One freshness rule against stale build data.** `stuck` / `waiting` events of epic mode are only
   evaluated when Jenkins is good on this step *and* the `BUILD_LIST` fact is younger than
   `LISTING_FRESH` (2 min; the Jenkins source polls every 10 s). This covers the outage, the
   first steps after it and a machine waking from sleep (the loop steps on the last, old snapshot).
   Time without a fresh listing does not count towards a wait: after a stale spell, each entry's
   wait restarts at the first fresh listing, so no `waiting` fires at `jenkins-back` or on wake.
   No settle timer, no sleep detection.
3. **Run folder replaces `--log-dir` in epic mode.** `.scratch/epic_run_<N>/`, or
   `.scratch/epic_run_<owner>_<repo>_<N>/` when the epic's repo is not the checkout's git remote.
   The CLI derives it, creates it before `--output` is opened and passes it as
   `WatchOptions.log_dir`: in epic mode the log dir *is* the run folder (no new option field).
   `--issues`, `--watch-only`, `--since` and a `--log-dir` other than its default are rejected
   with `--epic` (exit 2).
4. **`run.toml` is the run's state; the watcher only reads it.** A frozen `RunConfig`
   (`held`, `merge`, `merge_self`, `handoffs_done`, `added`, `declined`), re-read when the file's
   mtime changes. A file that doesn't parse keeps the last good values and prints one `note:`.
   The skill writes `run.toml` only with `save_file` (whole file), which is atomic
   (mcp-workspace `_write_file_atomically`: temp file + `os.replace`), so the watcher needs no
   "mtime at least 2 s old" rule. `edit_file` / `append_file` are not atomic and must not be used
   on `run.toml` (stated in the contract and the skill).
5. **One pure module for the run's rules: `hub/core/watch/epic_run.py`.** From the cached issues,
   the `LinkIndex`, the rows' PR cells, `RunConfig`, the registry and the labels it computes:
   - the **run set** (name in code: `RunSet.members`, not "member" — `epic.is_member` keeps its
     meaning): linked sub-issues, `owner/repo#N` refs under the epic body's
     `## Children in other repos` heading only, and `added`;
   - **outside blockers**: open native blockers of a member that are no member, transitively
     through watched-only issues, each with a reason (`""` = may be offered; an epic; a sub-issue of
     another epic; a repo without a `[coordinator.repos.*]` section). A blocker in a configured
     repo that is not cached yet is `known=False`: no `outside-blocker` until its cache entry
     shows it is no epic and no sub-issue of another epic;
   - the **decisions** in work order (`work_graph` + `rank_work` over `[epic, *members]`):
     `analyse`, `final-round`, `close-blocker`, `merge`, `outside-blocker`, `nothing-left`;
   - the **`status.md` rows** from the same pass, so the file and the events always agree.
6. **One dedupe for every decision event.** `EpicWatch` keeps `dict[IssueKey, state | None]` — the
   last decision state sent per key (member, outside blocker, or the epic for `nothing-left`). An
   event prints when the newly computed state differs. A held member's state becomes `None`, so a
   release fires again; a restart starts empty, so it re-sends the current state.
7. **Entry mechanics stay; only the candidate source changes.** `_prepare` takes the run set's
   members instead of `candidates()` alone; the `--issues` extras, `--since` findings and
   `--watch-only` paths leave `EpicWatch`. A member still joins at a bot or follow-up label and
   leaves after `your-turn` / `done`, so `problem`, `stalled`, `heartbeat`, `your-turn`, `stuck`,
   `waiting` and `done` work as today. Outside blockers are watch-scope keys and `status.md` rows
   only, not entries.
8. **End of the run:** `RESULT: done <epic>` (exit 0) once the epic is closed or every *unheld*
   member is finished (`epic_done` over the run set's members minus `held`).
8a. **Decisions need GitHub only.** Decision events and `status.md` come from the first GitHub
   read on (`_before_start` hook in `Watch.step`, GitHub half of the start gate), also while
   Jenkins is down at start; after the start `_decision_events` runs once per step, in `_results`.
9. **`status.md`** is rewritten only when its text changed, through a temp file and `os.replace`
   (as `save_cursor` in `utils/watch_follow.py` does); a failed replace (Windows lock) is retried on
   the next step. The watcher never deletes anything.
10. **`/epic_run` shrinks.** Epic mode: start
    `mcp-coder watch --epic N [--repo …] --output <run folder>/watch_<n>.out`, read `status.md`,
    one action per event, write `run.toml`, ask once per `outside-blocker`, clean up the run folder
    at the end. The list-mode rules move from `SKILL.md` to `watch_list_mode.md`.

## Decisions taken (defaults agreed in the plan review)

| Topic | Decision |
|---|---|
| Held members | Lose decision events only; `problem` / `stuck` / `your-turn` / `done` stay |
| Closed epic | Still ends the run with `RESULT: done <epic>` |
| Child under `## Children in other repos` in a repo without a section | No member: one `note:` line and a `status.md` row (`unwatched repo`) |
| `run.toml` with a wrong type or an unknown key | Parse error: keep the last good values, one `note:` |
| `run.toml` entries | Strings spelled as in events: `"43"` (epic's repo) or `"owner/repo#12"` |
| Outage lines | `Jenkins error: <error>` at outage start (unchanged), `jenkins-down: <error>` after the window, `jenkins-back` on recovery |
| Outside blockers | Scope keys + `status.md` rows; no entries, no per-entry events |

## Files

### Created

| Path | Content |
|---|---|
| `src/mcp_coder/hub/core/watch/run_state.py` | Run-folder I/O: `run_dir`, `RunConfig`, `parse_run_config`, `RunConfigReader`, `write_status` |
| `src/mcp_coder/hub/core/watch/epic_run.py` | Pure run rules: `body_children`, `RunSet`, `Outside`, `run_set`, `Decision`, `StatusRow`, `Plan`, `plan`, `status_markdown` |
| `tests/hub/core/watch/test_run_state.py` | Unit tests of `run_state.py` |
| `tests/hub/core/watch/test_epic_run.py` | Unit tests of `epic_run.py` (one fixture per event) |
| `tests/hub/core/watch/test_scenarios_epic_run.py` | Harness scenarios: decision events, `run.toml`, `status.md`, outside blockers |

### Modified

| Path | Change |
|---|---|
| `docs/hub/watch-contract.md` | Run folder section, new lines/events, epic exit codes, WX-43+, WC-100+, WC-83 and other epic rows |
| `docs/cli-reference.md` | `--epic`: run folder, rejected flags |
| `docs/hub/open-decisions.md` | D-31 rationale amended for epic mode |
| `docs/hub/watch-test-mapping.md` | Epic rows updated (the file still exists) |
| `src/mcp_coder/hub/core/watch/epic_watch.py` | Outage branch, quiet line before start, freshness rule, run set / run.toml / decisions / status.md wiring, extras and since paths removed |
| `src/mcp_coder/hub/core/watch/epic.py` | `candidates` takes `issues` + `links` instead of the snapshot; module docstring |
| `src/mcp_coder/hub/core/watch/step.py` | `_before_start` hook (default: no output change) |
| `src/mcp_coder/hub/core/watch/options.py` | `LISTING_FRESH`; `log_dir` docstring (epic: the run folder); `entries` docstring |
| `src/mcp_coder/cli/commands/watch.py` | Epic flag checks, run folder derived and created, `log_dir` passed |
| `tests/cli/commands/test_watch.py` | Epic flag rejections, run folder |
| `tests/hub/core/watch/test_scenarios_epic.py`, `test_scenarios_epic_end.py` | Exact outputs updated (WC-83 rewritten, `nothing-left` / `merge` lines, WC-78 / WC-80 / `--issues` tests removed or moved to `added`) |
| `tests/hub/core/watch/epic_helpers.py`, `harness.py` | Helpers: epic body, `blocked_by` refs, `run.toml` writer |
| `.claude/skills/epic_run/SKILL.md` | Epic mode reacts to events; bookkeeping removed |
| `.claude/skills/epic_run/watch_list_mode.md` | Receives the list-mode rules; epic-mode section rewritten |

## Steps

1. Contract and docs
2. Epic mode survives Jenkins outages
3. Run folder and CLI flags
4. `run.toml` reader
5. Run set and outside blockers (`epic_run.py`)
6. Decisions and `status.md` rows (`epic_run.py`)
7. `EpicWatch` wiring: run set, scope, `run.toml`, flag paths removed, done rule
8. `EpicWatch` wiring: decision events, dedupe, `status.md` (also before the start gate)
9. `/epic_run` skill
