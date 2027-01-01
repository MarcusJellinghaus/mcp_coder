# Step 1: atomic label update after dispatch

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only:
> write the tests first, then the code and docs, and make the project's checks pass.

## WHERE

- `src/mcp_coder/workflows/coordinator/core.py` (`DispatchResult`, `dispatch_workflow`)
- `src/mcp_coder/workflows/coordinator/cycle.py`
- `src/mcp_coder/hub/core/cycles/launch_bot_records.py`
- `docs/hub/data-model.md`, `docs/coordinator-vscodeclaude.md`, `docs/hub/watch-contract.md`

## WHAT

- Rename `DispatchResult.STARTED_LABEL_RATE_LIMITED = "started_label_rate_limited"` to
  `STARTED_LABEL_NOT_UPDATED = "started_label_not_updated"` everywhere.
- `dispatch_workflow` keeps its signature. `remove_labels` / `add_labels` are replaced by one
  `update_workflow_label` call.

## HOW

- In `core.py` import `update_workflow_label` from `...workflow_utils.label_transitions`
  (as `park.py` does) and `GitHubRateLimitError` from `...mcp_workspace_github`. Remove the
  `as_rate_limit` import.
- Resolve both IDs **before** `jenkins_client.start_job`:
  `load_label_catalogue().statuses[name].internal_id`.
- Update comments and docstrings in the three source files that name only the rate limit:
  `dispatch_workflow` "Returns", `DispatchCycleResult.failed`, the comments in
  `_dispatch_one` and `_run_cycle`, and `_apply_records`.

## ALGORITHM

```
cause, updated = "GitHub update failed", False
try: updated = update_workflow_label(issue_manager, from_id, to_id,
         validated_issue_number=number, log_level=logging.DEBUG)
except GitHubRateLimitError as exc: cause = str(exc)
if not updated: log ERROR; return STARTED_LABEL_NOT_UPDATED
log the existing success line (OUTPUT); return STARTED
```

ERROR text: `Issue #%d: Jenkins job started, label update failed (old label '%s',
intended label '%s'): %s`. Do not claim the old label is still set: the write can succeed
while the re-read after it fails.

## DATA

`DispatchResult`: `STARTED`, `NOT_STARTED`, `STARTED_LABEL_NOT_UPDATED`.

## Docs

- `data-model.md` §5.2, "Launch bot cycle": no replacement for `STARTED_LABEL_NOT_UPDATED`.
- `coordinator-vscodeclaude.md`, "Coordinator partial dispatch": job started but label update
  failed for any reason (rate limit included) → an ERROR names the issue, the command exits
  non-zero.
- `watch-contract.md` WX-48, reason column: dispatch no longer removes the old label before
  adding the new one. Keep the hold and the other reasons (a label read mid-change, a lagging
  blocker count in #1993, low GitHub budget).

## TESTS

Assert on `transition_issue_label`. A plain `MagicMock` manager makes the update look
successful, and `assert_not_called` on `add_labels` / `remove_labels` alone tests nothing.

- `tests/workflows/coordinator/test_core_dispatch.py`
  - success: `transition_issue_label` called once with
    `(123, "status-06:implementing", set(statuses) - {"status-06:implementing"})`;
    `add_labels` / `remove_labels` not called.
  - no job started (missing branch, invalid URL): `transition_issue_label.assert_not_called()`.
  - `return_value = False`: returns `STARTED_LABEL_NOT_UPDATED`, one ERROR with issue and
    both labels, no OUTPUT success line.
  - rate limit (`side_effect`): same result, one ERROR.
  - replace `test_label_swap_other_error_propagates`: a non-rate-limit `GithubException`
    now returns `STARTED_LABEL_NOT_UPDATED`.
- `tests/cli/commands/coordinator/test_commands.py`: parametrize
  `test_partial_dispatch_returns_1_without_cache_update` over rate limit and `False`.
- `tests/cli/commands/coordinator/test_commands_trust_gate.py`: add
  `transition_issue_label.assert_not_called()`; rename the result.
- `tests/cli/commands/coordinator/test_commands_output_lines.py`: the successful dispatch
  test sets `transition_issue_label.return_value = True`.
- `tests/workflows/coordinator/test_cycle.py`,
  `tests/hub/core/cycles/test_launch_bot_records.py`: rename, including the expected log text
  `started_label_not_updated`.

Slow or integration tests: none.
