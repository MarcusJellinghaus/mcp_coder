# Summary — #1956 watch: liveness while nothing runs, waiting since, less noise in epic mode

## Goal

Make a long `mcp-coder watch --epic …` run readable under a Claude Code Monitor:

1. A plain liveness line after 25 min of silence (epic mode).
2. `waiting:` lines end with `; waiting since HH:MM`.
3. The wait timer starts at the later of the label's first sighting and the entry's last build end (no false `EVENT: waiting` right after a long build).
4. `waiting:` prints only when its *cause* (the text without numbers) changes.
5. No `A → A` log-scan label lines; a label change prints once (the GitHub-read duplicate is suppressed).
6. A running build prints no line until its display name names the issue.
7. `EVENT: done` once per entry per watch run.

`jenkins_tools/watch*.py` stays untouched (#1878 removes it).

## Architectural / design changes

All changes stay inside the watch front-end (`src/mcp_coder/hub/core/watch/`); `hub/core` assess rules, sources, the engine and `utils/watch_follow.py` do not change. Front-ends still decide nothing beyond formatting and de-duplicating lines.

| Change | Design |
|---|---|
| Quiet-period line | `EpicWatch.step` wraps `Watch.step`: remembers when it last printed a line (`_said_at`); after the start, `QUIET_LINE_AFTER` (25 min, new constant in `options.py`) without a line → returns one stamped `still watching` line. Not an `EVENT:` line, so `/epic_run` does not stop. The follower's `EVENT` regex already matches any `[HH:MM:SS] ` line. |
| Wait start | New pure function `wait_start(previous, first_seen, builds)` in `state.py`: the latest of the stored start, `EntryState.first_seen` and the newest end (`jenkins_operations.builds.build_end`) of the entry's finished builds. Stored in the new field `EntryState.wait_from` and only ever raised, so the start does not move back when the entry's last build drops out of `BUILD_LIST` (`RECENT_LIMIT` newest builds per job path) and `EVENT: waiting` fires once per wait. |
| `waiting:` line | New pure helpers next to `waiting_text` in `labels.py`: `waiting_cause(text)` (digits removed) and `waiting_line(text, since)` (appends `; waiting since HH:MM`). One shared method `WatchChecks._waiting(...)` replaces the duplicated print-on-change block in list mode (`_row_checks`) and epic mode (`EpicWatch._row_event`). `EntryState.waiting` now stores the cause instead of the full text (`_holds` only tests it for `None`, unchanged). `EVENT: waiting` keeps its detail (the full reason) and uses the wait start for its `--idle` timer and its `_fresh` key. |
| Label lines | `_finished` drops the log-scan line when from equals to. New field `EntryState.logged` (label last announced by a log-scan line); `_label_line` skips the GitHub-read `label:` line when the read equals it, still updates `printed` / `first_seen` / `idle_anchor` and still prints `PR created`. All modes (shared code). |
| Unnamed running build | New `named(build)` in `watch/builds.py` (`not is_unnamed(display_name, number)`, the existing `jenkins_operations.executor` helper that `since.py` and the hub's waiting-build cells use). `_build_lines` and `EpicWatch._baseline` ignore running builds that are not named — neither printed nor recorded in `statuses` — so the `running` line prints once the name is set. Everything else (`any_running`, label results, hub rules) still sees the build. |
| `done` once | `EpicWatch._label_event` passes a `done` event through `_fresh(("done", entry.key))`. |

## Files

Modified:

| File | Change |
|---|---|
| `docs/hub/watch-contract.md` | Line-format rows, fixed-timers row, `--idle` row, WX-40–WX-42, WC-71/74/75/76/84 and other affected rows, new WC-96–WC-99 |
| `.claude/skills/jenkins_watch/SKILL.md` | `label:` pair → one line; `waiting:` description |
| `src/mcp_coder/hub/core/watch/state.py` | `EntryState.logged`, `EntryState.wait_from`; `EntryState.waiting` doc (cause); `wait_start()` |
| `src/mcp_coder/hub/core/watch/labels.py` | `waiting_cause()`, `waiting_line()` |
| `src/mcp_coder/hub/core/watch/builds.py` | `named()` |
| `src/mcp_coder/hub/core/watch/options.py` | `QUIET_LINE_AFTER` |
| `src/mcp_coder/hub/core/watch/step.py` | `_finished`, `_label_line`, `_build_lines` |
| `src/mcp_coder/hub/core/watch/checks.py` | `_waiting()`; `_row_checks` uses it |
| `src/mcp_coder/hub/core/watch/epic_watch.py` | `step()` override, `_baseline`, `_label_event`, `_entry_events`, `_row_event` |
| `tests/hub/core/watch/test_scenarios_issue.py` | Label-line, unnamed-build, `waiting since` expectations; new WC tests |
| `tests/hub/core/watch/test_scenarios_issues.py` | Label-line and `waiting since` expectations |
| `tests/hub/core/watch/test_scenarios_epic.py` | WC-71/74/75/76/84 updates; new WC tests |
| `tests/hub/core/watch/test_scenarios_all.py` | Expectations that change with the label lines (if any) |

Created: none (besides these plan files). No new modules or packages.

## Steps

1. Contract and `/jenkins_watch` skill (docs only).
2. Label lines: no `A → A`, GitHub-read duplicate suppressed.
3. Unnamed running build held until named.
4. `EVENT: done` once per entry.
5. `waiting:` line: cause, wait start, `waiting since`.
6. Epic quiet-period line.
