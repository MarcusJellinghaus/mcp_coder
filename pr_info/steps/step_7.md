# Step 7 — Bot `run_auto_merge` for a project directory only, on the shared check and attempt

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`: rewrite `run_auto_merge` in `src/mcp_coder/workflow_steps/merge.py` as check → attempt → rebase once → retry on top of `merge_check`, for a project directory only. Remove the repo-URL mode, `_check_alert_gate` and `_alert_check_failed`. Apply the two decided changes (head check after the alert wait; 409 ends on `pr_created`). Update the tests and the part 2 docs. One commit.

## WHERE

- `src/mcp_coder/workflow_steps/merge.py`
- Tests: `tests/workflow_steps/test_merge.py`, `test_merge_reasons.py`, `test_merge_alerts.py`, `test_merge_check.py`, `test_phase_lines_rebase_merge.py`, `tests/workflows/fix_ci/test_output_lines.py`, `tests/workflows/fix_conflict/test_output_lines.py` (patch targets, if affected); delete `tests/workflow_steps/test_merge_repo_url.py`.
- Docs: `docs/configuration/config.md` (409 row of the auto-merge outcome table), `docs/processes-prompts/processes/71-pr-follow-up.md` (409 in the `status-99f` row), `docs/architecture/architecture.md` (the `workflow_steps` row: `merge_check.py` holds the shared check and attempt used by auto-merge, the hub and `gh-tool merge-pr`; `merge.py` is the bot), `docs/hub/data-inventory/pr.md` and `repo.md` (references to `merge.py:<line>`, `_check_alert_gate`, `run_auto_merge` for the hub → the new names).

## WHAT

```python
@log_phase("auto_merge")
def run_auto_merge(
    project_dir: Path, branch: str, *, verified_sha: str | None = None
) -> MergeOutcome: ...

def _merge_with_rebase(
    project_dir: Path, branch: str, pr: PullRequestData, verified_sha: str | None
) -> MergeOutcome: ...                         # the two-attempt loop
def _check_outcome(check: MergeCheck, sha: str | None) -> MergeOutcome: ...
def _attempt_outcome(attempt: MergeAttempt) -> MergeOutcome: ...
def _exception_outcome(exc: Exception) -> MergeOutcome: ...   # re-raises other exceptions
```

`_failed(result, state=None, rebase=None)` keeps its warning log and builds `MergeOutcome("merge_failed", merge_failed_fields(...), reason="merge_failed")`; drop its `reason` / `extra` parameters. `_conflict_fields`, `merge_failed_fields`, `auth_failed_fields`, `resolve_merge_issue_number` stay.

## HOW

- `target` becomes `project_dir: Path`; the `ValueError` for a missing `verified_sha` goes. `verified_sha` stays (create-pr skips the first CI poll with it).
- Remove `# pylint: disable=too-many-return-statements  # noqa: C901  # complexity baseline, #1891` and the unreachable trailing return if the loop structure no longer needs it.
- The `try` / `except` in `run_auto_merge` covers the PR lookup, the check, the attempt, the mergeable poll and the rebase.
- Module docstring: describe the bot only (project directory, rebase once, shared check in `merge_check`).

## ALGORITHM

```
run_auto_merge:
  try:
    pr = find_single_pr(project_dir, branch)
    if pr is None: return MergeOutcome("pr_created", reason="pr_changed")
    if verified_sha is not None and pr["head_sha"] != verified_sha:
        warn "Auto-merge skipped: PR head no longer matches verified %s"; return pr_created / pr_changed
    return _merge_with_rebase(project_dir, branch, pr, verified_sha)
  except Exception as exc: return _exception_outcome(exc)     # rate limit → pr_created/rate_limited + reset; 401/403 → merge_failed + auth_failed_fields; else raise

_merge_with_rebase:
  sha = verified_sha
  for attempt in (1, 2):
    wait_ci = sha is None;  sha = get_latest_commit_sha(project_dir) if wait_ci else sha
    check = check_merge(project_dir, branch, pr["number"], sha, wait_ci=wait_ci)
    if not check.ready: return _check_outcome(check, sha)
    merge = squash_merge(project_dir, pr, sha)                 # sha is a str here: check returned pr_changed for None
    if merge.kind != "refused" or attempt == 2: return _attempt_outcome(merge)
    state = poll_mergeable_state(project_dir, branch); if state not in ("dirty", "behind"): return _failed(merge.result, state)
    rebase once (log "Auto-merge: PR is %s, rebasing once"); conflict → pr_merge_conflict + _conflict_fields; not ok → _failed(result, state, rebase)
    sha = None                                                 # re-poll CI on the new HEAD; the PR object is stale, no head comparison
```

`_check_outcome`: `ci_failed` → OUTPUT "Auto-merge: CI failed on %s", `MergeOutcome("failing_ci")`; `ci_not_green` → the soft-pass warning, `MergeOutcome("pr_created")`; `alert_check_failed` → warning "Auto-merge alert check failed: %s", `merge_failed` with `(("Stage", "Auto-merge alert check"), ("Error", detail or "unknown"))`, reason `alert_check_failed`; `pr_changed` → the head warning; all others → `MergeOutcome("pr_created", reason=check.reason, rate_limit_reset=check.rate_limit_reset)`.

`_attempt_outcome`: `merged` → `MergeOutcome("merged")`; `pr_changed` → warning "Auto-merge skipped: PR changed (409)", `pr_created` / `pr_changed`, no fields (**decided change**); `rate_limited` → warning "Auto-merge stopped: GitHub returned 429", `pr_created` / `rate_limited`; `refused` (attempt 2) and `error` → `_failed(merge.result)`.

## DATA

- `MergeOutcome` unchanged. Outcomes: `merged`, `pr_created` (reasons `pr_changed`, `alerts_open`, `rate_limited`, or none for a soft pass), `failing_ci`, `pr_merge_conflict`, `merge_failed`.

## TESTS

`_check_alert_gate` is removed, so every test that patches or calls it changes in this step: `test_merge.py`, `test_merge_reasons.py` and `test_merge_alerts.py` (search `tests/` for `_check_alert_gate`: nothing may remain). The step ends with all tests passing.

- `test_merge.py`: the fixture patches `PullRequestManager`, `CIResultsManager`, `_poll_for_ci_completion` and `run_alert_gate` in `mcp_coder.workflow_steps.merge_check` (`run_alert_gate` returns `AlertGateResult("clear", feedback=<clean feedback>)` and replaces the `_check_alert_gate` mock; `assert_called_once_with(_PROJECT, 7, _SHA)` still holds). `get_latest_commit_sha` and `poll_mergeable_state` stay patched in `merge`.
  - `test_alert_gate_outcome_is_returned_without_merge` scripts `AlertGateResult("check_failed", "<detail>")` and expects `merge_failed` with `Stage` "Auto-merge alert check" and `Error` "<detail>".
  - `test_409_is_merge_failed_without_poll` → rename to `test_409_is_pr_created_without_poll`: `label_id == "pr_created"`, `reason == "pr_changed"`, no fields, no poll, no rebase (decided change).
  - New: head moved during the alert wait → `pr_created` / `pr_changed`, alert gate called once, no merge.
  - New: `verified_sha` differs from the looked-up PR's `head_sha` → `pr_created` / `pr_changed`, alert gate not called.
  - New: after a rebase no comparison with the stale PR object; the retry polls CI on the new HEAD (existing `test_rebase_then_merged` covers it if it asserts the second CI poll; add the assertion otherwise).
- `test_merge_reasons.py`: same patch targets; the `merge_409` case expects `pr_created` / `pr_changed` (decided change); `TestCheckAlertGateReasons` becomes bot cases through `run_auto_merge` with `run_alert_gate` scripted (open alerts, rate-limited alerts with reset, check failed → `merge_failed` / `alert_check_failed`, unavailable non-rate-limit → `alert_check_failed`). The neutral reasons of the gate are already covered in `test_merge_check.py`.
- `test_merge_alerts.py`: drop the `_check_alert_gate` import. The `TestCheckAlertGate` and `TestWaitForCodeScanning` cases that call `_check_alert_gate(_PROJECT, 7, _SHA)` directly are rewritten so the project-directory alert-outcome coverage stays: a case that asserts a `MergeOutcome` (clear → merged, open alerts → `pr_created` / `alerts_open`, check failed → `merge_failed` with Stage / Error, rate limit → `pr_created` / `rate_limited` with reset, a raised 401 / rate limit) runs through `run_auto_merge(_PROJECT, _BRANCH, verified_sha=_SHA)` with the file's real-gate mocks; a case that asserts only the gate's neutral verdict (wait, sleep, CodeQL run on the SHA) calls `check_merge(_PROJECT, _BRANCH, 7, _SHA)` and moves to `test_merge_check.py`. Keep `TestRunAutoMergeRealGate`; its patch targets (`PullRequestManager`, `CIResultsManager`, `_poll_for_ci_completion`) point at `mcp_coder.workflow_steps.merge_check`, `get_latest_commit_sha` and `poll_mergeable_state` stay in `merge`.
- `test_phase_lines_rebase_merge.py`: delete `test_auto_merge_value_error_logs_error`; `test_auto_merge_without_single_pr_logs_ok` patches `merge_check.PullRequestManager`.
- Delete `tests/workflow_steps/test_merge_repo_url.py` (its outcome cases moved to the hub tests in step 6; `test_missing_verified_sha_raises` loses its subject).
- Create-pr, fix-ci and fix-conflict tests stay green (`tests/workflows/create_pr/`, `tests/workflows/fix_ci/`, `tests/workflows/fix_conflict/`, `tests/workflow_steps/test_merge_finish.py`).
- Slow / integration tests: none.
