# Step 2 — Move the alert-gate tests into `test_merge_alerts.py`

Read `pr_info/steps/summary.md` first. Step 1 must be committed. One commit, tests only (plus a
whitelist comment).

## LLM prompt

> Implement step 2 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_2.md`.
> Pure test move (issue #1693): move `GateMocks`, the `_gate` fixture and `TestRunAlertGate`
> from `tests/workflow_steps/test_merge_helpers.py` into `tests/workflow_steps/test_merge_alerts.py`
> as whole statements, delete the helpers that only they used, fix imports, update the vulture
> comment, then run all final checks of the issue and make one commit.

## Preconditions

- If `src/mcp_coder/workflow_steps/merge_alerts.py` does not exist, or `TestRunAlertGate` is not in
  `tests/workflow_steps/test_merge_helpers.py`: write one line to `pr_info/.blocked.txt` and stop.
- Before editing, run the targeted pytest (see "Checks") and note the passed count.

## WHERE

- `tests/workflow_steps/test_merge_alerts.py` (receives the tests)
- `tests/workflow_steps/test_merge_helpers.py` (loses them)
- `vulture_whitelist.py` (comment only)

## WHAT — moved unchanged

```python
@dataclass
class GateMocks:            # pr_manager: MagicMock, ci_manager: MagicMock

@pytest.fixture(name="gate")
def _gate() -> Iterator[GateMocks]: ...   # patches f"{_ALERTS}..." since step 1

class TestRunAlertGate:     # test_clear, test_open_alert, test_unavailable_error_is_check_failed,
                            # test_unavailable_rate_limit (2 params),
                            # test_code_scanning_failure_is_check_failed, test_auth_error_propagates
```

## HOW

- `test_merge_alerts.py`:
  - Place `GateMocks`, `_gate` and `TestRunAlertGate` after the existing `mocks` fixture /
    `_fields` helper (before `TestWaitForCodeScanning`).
  - They use this file's existing `_feedback`, `_github_error`, `ALERT`, `_run`, `_PROJECT`, `_SHA`
    and `_ALERTS` (same results; `_feedback` here only adds an optional `skipped` argument).
  - Add `from mcp_coder.workflow_steps.merge_alerts import AlertGateResult, run_alert_gate`.
    `logging`, `Iterator`, `dataclass`, `MagicMock`, `RetryError`, `GithubException` are already
    imported.
  - Update the module docstring only if it no longer names what the file tests (it already says
    "alert gate: CodeQL wait, alerts read, real-gate runs" → leave it).
- `test_merge_helpers.py`:
  - Delete `GateMocks`, `_gate`, `TestRunAlertGate`, `_feedback`, `_github_error`, `ALERT`, and the
    `_ALERTS` constant added in step 1.
  - Remove imports left unused (expected: `logging`, `Iterator`, `dataclass`, `MagicMock`,
    `RetryError`, `GithubException`, `AlertGateResult`, `run_alert_gate`); confirm with
    `run_ruff_check` (F401).
  - Keeps `TestCheckCiOnSha`, `TestPrHeadSha`, `TestSquashMerge`, `_pr`, `_run`, `_MODULE`.
- `vulture_whitelist.py`: in the comment above `_._gate`,
  `workflow_steps/test_merge_helpers.py` → `workflow_steps/test_merge_alerts.py`.

## ALGORITHM (procedure)

```
baseline = targeted pytest passed count
cut GateMocks, _gate, TestRunAlertGate from test_merge_helpers -> test_merge_alerts
delete _feedback/_github_error/ALERT/_ALERTS in test_merge_helpers; drop unused imports
add merge_alerts import in test_merge_alerts; edit vulture comment
run all checks; passed count == baseline; commit
```

## DATA

None changed.

## Checks

Unit marker filter as in `step_1.md`.

1. `run_format_code`
2. `run_ruff_check`, `run_mypy_check`
3. Targeted pytest with the unit filter on `tests/workflow_steps/test_merge*.py` (6 files),
   `tests/workflow_steps/test_phase_lines_rebase_merge.py`,
   `tests/workflows/fix_ci/test_output_lines.py` — passed count equals the baseline.
4. Full unit suite once.
5. `run_pylint_check`, `run_vulture_check`, `run_lint_imports_check`, `run_tach_check`
   (the issue's acceptance criteria name them).
6. `check_file_size(max_lines=650)` — none of the files listed in the summary's acceptance
   criteria appears.
7. `git` diff `main...HEAD` (compact): only moves, imports, patch targets, `caplog` names,
   `__all__`, module headers, doc names and the whitelist comment remain.
8. Commit (paths only): `test(merge): move alert-gate tests to test_merge_alerts.py (#1693)`.
