# Summary — #1586 Jenkins watch: "stuck" via `check_label_mismatch`; `WORKFLOW_MAPPING` to config

Part of epic #1561 (step F15). F2 (#1573, PR #1635) added the pure rule function
`check_label_mismatch` (`jenkins_operations/label_mismatch.py`) that the hub uses. This PR makes
Jenkins watch use the same rule, so hub and watch call a label "stuck" for the same reasons (D-05).

## Behaviour change

- `RESULT: stuck` changes meaning for bot labels of entries **with a Jenkins listing**: it now comes
  from M1 (busy label, no build of its step running or queued, 3 min grace, read after the step's last
  build ended) or M3 (the step's build ended, the issue was read after that, the label is still the
  step's dispatch/busy label set before the end). Output: `RESULT: stuck <label> (<reason>)`; in list
  mode the reason comes before `; listed HH:MM:SS`.
- A waiting `bot_pickup` label never ends the watch as `stuck`: the watch prints
  `MismatchResult.reason` (e.g. `waiting: executors unknown`) once per change, and the `--idle` gate
  ignores such entries, so the watch can end `idle`.
- Unchanged: entries **without** a Jenkins listing (list-mode entries without a
  `[coordinator.repos.*]` section) keep the 10-min rule (`timeout_result`); `bots_follow_up` labels
  (status-10) keep `your-turn` after 10 min in `--issue` mode and no timeout in list mode.

## Architectural / design changes

1. **`WORKFLOW_MAPPING` moves to the foundation layer.** New pure-data module
   `mcp_coder/config/workflow_mapping.py` holds `WorkflowConfig`, `WORKFLOW_MAPPING` and the derived
   lookups `STEP_OF_LABEL`, `DISPATCH_OF_STEP`, `BUSY_OF_STEP` (moved from
   `hub/core/assess/jenkins_mismatch.py`). `workflows/coordinator/workflow_constants.py` is deleted,
   no re-export (also not from `workflows/coordinator/__init__.py`). Coordinator, hub, watch and tests
   import from `mcp_coder.config.workflow_mapping`. No new tach / import-linter edge:
   `jenkins_tools → config` is already allowed; `jenkins_tools → workflows.coordinator` stays forbidden.
2. **New pure adapter `jenkins_tools/watch_stuck.py`.** `stuck_check(entry, labels, builds, now,
   waiting)` builds `MismatchFacts` from a watch `Entry` and calls `check_label_mismatch`. It calls
   the `waiting` callback (→ `repo.waiting`, one `get_recent_builds` request) only when the first
   evaluation returns M1 or `waiting`; a waiting executor build counts as the entry's own step queued
   (the waiting build is unnamed, its step is unknowable). `running=None`, `reachable=True`,
   `executors=None` (no queue / overview query in the watch).
3. **Watch wiring (`watch.py`) stays small.** The rule runs in the existing per-entry label-check loop
   of `poll()`, right after `check_labels(entry)`, only when the repo's GitHub check works and the
   entry's own build is not running. So it runs at the read cadence (5 min `--issue`, 2 min list mode,
   plus after a finished build) — no new loop, no new timer. The old 10-min loop stays for entries
   without a listing and follow-up labels; it skips bot labels of entries with a listing.
4. **Entry state** (`watch_issues.Entry`):
   - `status_first_seen_at: datetime | None` — wall clock, timezone-aware; set in `check_labels` on a
     label change; `on_finished` sets it to `max(status_first_seen_at, build end)` when it records a
     log label (a build ending on its start label must not fire M3 at once).
   - `read_at` — a read-only **property** returning `last_read.read_at` (no state to keep in sync).
   - `wait_reason: str | None` — last printed waiting reason; drives "print on change" and the
     `--idle` gate; cleared on label change.
   - `last_active` (monotonic) is unchanged and keeps driving the follow-up / no-listing timers.
   - "Has a Jenkins listing" = `entry.prefix is not None`.
5. **`IssueRead.read_at`** (new field, default `None`) is filled by `read_issues` from
   `get_issue_cache_last_checked` (already called, result was dropped). `current_status` docstring no
   longer claims `read_at` must be the caller's own read time. Never `updated_at`.
6. **`Options.repo`** (new field, default `None`): `watch_cli` passes `--repo`; `watch()` builds the
   `--issue` entry as `Entry("", options.issue, prefix=options.repo)`.
7. **Constant rename:** `COORDINATOR_IDLE_MINUTES` → `IDLE_MINUTES` (follow-up and no-listing entries).

## Files

Created:
- `src/mcp_coder/config/workflow_mapping.py`
- `src/mcp_coder/jenkins_tools/watch_stuck.py`
- `tests/config/test_workflow_mapping.py`
- `tests/jenkins_tools/test_watch_stuck.py`

Deleted:
- `src/mcp_coder/workflows/coordinator/workflow_constants.py`

Modified (source):
- `src/mcp_coder/hub/core/assess/jenkins_mismatch.py`, `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/workflows/coordinator/__init__.py`, `core.py`, `cycle.py`
- `src/mcp_coder/jenkins_operations/console_log.py` (`IssueRead.read_at`, `current_status` docstring)
- `src/mcp_coder/jenkins_tools/watch.py`, `watch_issues.py`, `watch_labels.py`, `watch_output.py`,
  `watch_cli.py`
- `vulture_whitelist.py` (comment)

Modified (tests):
- `tests/hub/core/assess/test_jenkins_mismatch.py`
- `tests/workflows/coordinator/test_core_dispatch.py`, `test_command_templates.py`
- `tests/jenkins_tools/test_watch.py`, `test_watch_github.py`, `test_watch_list.py`,
  `test_watch_cli.py`, `test_watch_issues.py`, `test_watch_labels_github.py`

Modified (docs / skills):
- `.claude/skills/jenkins_watch/SKILL.md`, `.claude/skills/epic_run/SKILL.md`,
  `.claude/skills/epic_run/watch_list_mode.md`
- `docs/hub/architecture.md`, `docs/hub/data-model.md`, `docs/hub/data-inventory/status-label.md`,
  `docs/hub/data-inventory/jenkins.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`

## Steps (one commit each)

1. Move `WORKFLOW_MAPPING` + lookups to `config/workflow_mapping.py`; delete `workflow_constants.py`.
2. `IssueRead.read_at` filled by `read_issues`; `current_status` docstring.
3. `watch_stuck.py` adapter, `Entry.status_first_seen_at`, `Entry.read_at` property; table tests.
4. `Options.repo` from `--repo`; `--issue` entry prefix.
5. Test harness: `FakeClock.utc()`, `utcnow` passed by all watch test runners, fakes stamp `read_at`.
6. Wire the rule into `watch.py` (first-seen, wait line, `--idle` gate, stuck output, rename);
   rewrite the stuck tests.
7. Docs and skills.

## Checks (every step)

`run_format_code`, then pylint, mypy, pytest (fast unit set, `-n auto`), plus `run_tach_check`,
`run_lint_imports_check`, `run_vulture_check` and `check_file_size` where the step touches imports or
file sizes.
