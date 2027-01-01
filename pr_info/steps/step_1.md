# Step 1: Port workflow coverage (tests only)

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`, then implement step 1.
> Change test files only. Port only what the target file does not already cover.
> All tests must pass against the unchanged source.

## WHERE / WHAT
Under `tests/workflows/vscodeclaude/`.

| Target | Add |
|---|---|
| `test_status_rows.py` | DELETE and KEEP_ACTIVE action texts; `(Closed)` row for an existing folder; stale status shows `-> <stale_target>`; `status-01` without branch stays `create`; `Running (<rule>)`; untrusted key on a session / needs-branch / awaiting-merge row is not marked; no input gives `[]` |
| `test_types.py` (`TestSessionAssessmentSerializer`) | from `test_explain.py::TestRenderExplain`: every signal field, winning rule, action and folder in `to_explain()`; the transition block |
| `test_cycle.py` | see below |
| `test_intervention.py` | launch gets `issue_manager` and `is_intervention=True` |
| `test_templates.py` | `TestTemplates` from `tests/cli/commands/coordinator/test_vscodeclaude_cli.py`, minus cases already there |
| `test_eligible_launch.py` | `test_process_eligible_issues_at_capacity_log_is_debug` |
| `test_active_set_invariant.py` | rewrite `test_launch_builds_once_and_applies_once` to call `run_launch_cycle`; leave the status test |

Cycle cases (all with a supplied cache):
- rate limit from `build_assessments`: second, offline call; cleanup and apply run;
  restart and launch do not; `GitHubRateLimitError` raised
- restart records one session then hits a limit: `Restarted: ...` still logged
- rate limit wrapped in a `ValueError` during launch is recognised
- other errors from launch and from `build_assessments` are re-raised unchanged; the latter
  before cleanup
- capacity log: `at capacity (2/2)` with folder basenames; below capacity
  `No new sessions started (active: 0/3)`

## HOW
- Extend the existing helpers: `_rows()`, `cycle_mocks`, `_run()`, `make_sample_assessment()`,
  `make_assessment()`.
- Give `_run()` an optional `cached_issues_by_repo` argument. Keep every cycle call in
  `test_cycle.py` going through `_run()`, so later signature changes happen in one place.
- Assert on `StatusRow` fields, never on printed table text.
- Do not port: `get_next_action`, `display_status_table` printing, `render_explain` joining,
  `collect_status`, argument parsing.

## ALGORITHM / DATA
None.

## TESTS
The files above. Slow / integration: none.
