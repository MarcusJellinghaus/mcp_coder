# Step 2 — Test split: back-off and launch sections into new files

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`), then
> implement Step 2 of issue #1778. Step 1 (source split) is done. This step only moves
> tests: whole test functions, parametrize decorators and helpers move unchanged; only
> imports change. Shared helpers stay in the original files and the new files import
> them — no helper modules, no renames, no conftest edits. Produce exactly one commit.

## WHERE

- `tests/hub/core/cycles/test_interactive_launch_backoff.py` — **new** (~210)
- `tests/hub/core/cycles/test_interactive_launch.py` — modified (~495)
- `tests/hub/core/cycles/test_interactive_reconcile_launch.py` — **new** (~225)
- `tests/hub/core/cycles/test_interactive_reconcile.py` — modified (~470)

## WHAT

### A. `test_interactive_launch.py` → `test_interactive_launch_backoff.py`

Move the `# --- back-off on the timer path` section: the section comment, `KEY5`,
`LAUNCH_ROW5`, `RESTART_ROW5`, `DELETE_ROW5`, `_backoff_snapshot`, `_backoff_cycle`,
`_backoff_of` and its 11 test functions (15 collected tests):
`test_timer_run_without_back_off_skips_nothing`,
`test_timer_run_skips_an_issue_until_its_back_off_expires`,
`test_skip_issues_are_casefolded`,
`test_failed_retry_on_the_timer_path_renews_the_back_off`,
`test_retry_held_as_skip_by_the_fresh_decision_keeps_the_back_off`,
`test_launch_retry_of_an_issue_with_a_session_keeps_the_back_off`,
`test_successful_retry_on_the_timer_path_clears_the_back_off`,
`test_launch_retry_at_capacity_keeps_the_back_off`,
`test_capacity_of_another_repo_does_not_keep_the_back_off`,
`test_expired_key_no_longer_planned_is_dropped`,
`test_rate_limited_timer_run_leaves_the_back_off`.

`test_both_locks_are_held_while_launch_runs` **stays** in `test_interactive_launch.py`
(it is a timer-run test; it ends up as the last test of the file).

New file header: module docstring, e.g.
`"""Tests for the timer-path back-off of the Launch interactive cycle."""`, and imports:

- `Sequence`, `timedelta`, `Any`, `pytest`
- `interactive_launch` module; `STATUS_ROWS_KEY`, `InteractiveLaunchCycle` from
  `interactive_launch`; `BACKOFF_BASE`, `Backoff` from `interactive_plan`
- `Fact`, `HubSnapshot` from `hub.core.model`; `GitHubRateLimitError`
- `CONFIRMING_REASON` (`assessment_layers`), `DELETE_FAILED_REASON` (`cleanup`),
  `SessionAction`, `StatusRow` (`types`)
- `NOW`, `make_issue` from `tests.hub.conftest`; `make_session` from
  `tests.hub.session_fixtures`
- `_o`, `FakeLaunch`, `_store`, `_cycle`, `_snapshot`, `_ctx`, `_row` from
  `tests.hub.core.cycles.test_interactive_launch` — **not** `CONFIG` (unused → F401)

Original drops now-unused imports: `Backoff`, `BACKOFF_BASE`, `CONFIRMING_REASON`,
`DELETE_FAILED_REASON`, `make_session`.

### B. `test_interactive_reconcile.py` → `test_interactive_reconcile_launch.py`

Move the whole `# --- launch` section unchanged (12 tests, incl. `_in_grace` and
`test_timer_run_wakes_at_the_grace_end_of_a_session_in_grace`):
`test_launch_runs_under_sessions_lock_only`,
`test_launch_at_capacity_counts_a_within_grace_session`,
`test_launch_skipped_when_the_store_has_a_session_for_the_key`,
`test_a_start_takes_a_slot_for_the_next_launch`,
`test_a_session_started_during_the_batch_counts_against_capacity`,
`test_a_restart_takes_a_slot_for_the_next_launch`,
`test_launch_not_started_records_skipped_and_backs_off`,
`test_backed_off_key_is_not_planned_until_retry_at`,
`test_wake_at_follows_the_back_off`,
`test_inactive_session_in_grace_is_stamped_once_grace_ends`,
`test_active_session_in_grace_does_not_wake`,
`test_timer_run_wakes_at_the_grace_end_of_a_session_in_grace`.

New file header: module docstring, e.g.
`"""Tests for the launch operations of the Launch interactive cycle's requested run."""`,
and imports:

- `logging`, `timedelta`, `Any`, `pytest`
- `interactive_launch` module (the moved
  `test_a_session_started_during_the_batch_counts_against_capacity` patches
  `interactive_launch.stamp_inactive_since` itself — target unchanged)
- `LAUNCH_CAPACITY`, `LaunchCapacity` from `interactive_launch`;
  `NOT_STARTED_REASON` from `interactive_ops`; `BACKOFF_BASE`, `Backoff` from
  `interactive_plan`; `LOGGER_NAME` from `launch_log`
- `ItemState`, `due` from `hub.core.scheduler`; `LAUNCH_GRACE_SECONDS` from
  `vscodeclaude.detection`; `SessionAction`, `VSCodeClaudeSession` from `types`
- `NOW` from `tests.hub.conftest`; `make_session` from `tests.hub.session_fixtures`
- `Fakes`, `_assessment`, `_ctx`, `_launch_lines`, `_outcomes`, `_row`, `_snapshot`
  from `tests.hub.core.cycles.test_interactive_reconcile`
- the fixture:
  `from tests.hub.core.cycles.test_interactive_reconcile import fixture_fakes as fixture_fakes`
  (precedent: `tests/jenkins_tools/test_watch_epic.py`)

Original drops now-unused imports: `logging`, `Backoff`, `ItemState`, `due`,
`LAUNCH_GRACE_SECONDS`, `NOT_STARTED_REASON`. `_launch_lines` stays defined there
(the new file imports it); `BACKOFF_BASE` stays (restart tests).

Let ruff (F401) confirm the import lists; fix only imports.

## HOW

Move whole top-level statements by hand (test sections, not symbols with project-wide
references). No conftest edits; no `pytestmark` exists in either original, so none to copy.

## ALGORITHM

None — tests are moved, not changed.

## DATA

Collected counts (`--collect-only -q -n 0`, unit filter) must be:

| File | Count |
|------|-------|
| `test_interactive_launch.py` | 25 |
| `test_interactive_launch_backoff.py` | 15 |
| `test_interactive_reconcile.py` | 16 |
| `test_interactive_reconcile_launch.py` | 12 |

If the sums differ from 40 and 28: write one line to `pr_info/.blocked.txt` and stop.

## Done when (acceptance criteria of the issue)

- Collected counts as above.
- `check_file_size(max_lines=650)` passes for every source and test file of this issue.
- Full unit suite plus the `hub_ui_integration` marker pass; pylint, vulture,
  lint-imports and tach pass (the issue requires these), together with the
  project's usual checks.
- Compact diff of the whole branch shows only moves, imports and the allowed edits.
- One commit, e.g. `test(hub): split interactive_launch and reconcile tests`.
