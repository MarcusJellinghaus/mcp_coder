# Step 2: CI result lines with a level argument; OUTPUT from `check_and_fix_ci`

## LLM prompt

Read `pr_info/steps/summary.md` (section "Shared lines get a level argument"),
then implement `pr_info/steps/step_2.md`. Write the tests first
(`tests/workflow_steps/test_ci_log_levels.py`), then change
`workflow_steps/ci.py`. Run the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflow_steps/ci.py`
- New test file: `tests/workflow_steps/test_ci_log_levels.py`
  (do not grow `tests/workflow_steps/test_ci.py`, it is at 744 lines)

## WHAT

```python
def _poll_for_ci_completion(
    ci_manager: CIResultsManager,
    branch: str,
    expected_sha: str | None = None,
    log_level: int = logging.INFO,
) -> tuple[CIStatusData | None, bool]: ...
```

`check_and_fix_ci` signature unchanged.

## HOW

- `from mcp_coder.utils.log_utils import OUTPUT`.
- In `_poll_for_ci_completion`, the **result lines** use
  `logger.log(log_level, ...)`: the lookup `CI_API_ERROR: Could not retrieve CI
  status …`, `CI_API_ERROR: GitHub lookup failed %d consecutive time(s) …`,
  both `CI_TIMEOUT` lines, `CI_NOT_CONFIGURED`, `CI_PASSED`,
  `CI run completed with conclusion: …`. Debug lines and the
  `CI polling heartbeat` INFO line are unchanged. Document `log_level` in the
  docstring ("level of the result lines").
- `_wait_for_new_ci_run`: its `CI_API_ERROR` line → `logger.log(OUTPUT, …)`.
  `Waiting for new CI run to start...`, `New CI run detected: …` stay INFO; the
  `No new CI run detected after 30s` WARNING stays.
- `check_and_fix_ci`:
  - its own `CI_API_ERROR: Could not retrieve CI status …` (CIResultsManager
    creation) → OUTPUT;
  - both `_poll_for_ci_completion` calls pass `log_level=OUTPUT` (initial poll
    and the poll inside the fix loop);
  - `CI fix attempt n/4 (sha: …)` → OUTPUT;
  - `Starting CI check and fix process...`, `Polling for CI completion...`,
    `Waiting for new CI run to complete...` stay INFO.
- `merge.py` and `create_pr/post_creation.py` are not touched here (they use
  the INFO default; create-pr switches to OUTPUT in step 15).

## ALGORITHM

```
for each result line in _poll_for_ci_completion:
    logger.log(log_level, <same message>)
check_and_fix_ci:
    status, ok = _poll_for_ci_completion(..., log_level=OUTPUT)
    loop: log OUTPUT "CI fix attempt"; ... _poll_for_ci_completion(..., log_level=OUTPUT)
```

## DATA

Return values unchanged.

## Tests (`tests/workflow_steps/test_ci_log_levels.py`)

Mock `CIResultsManager` / `get_latest_ci_status` and patch
`mcp_coder.workflow_steps.ci.time.sleep` (see `tests/workflow_steps/test_ci.py`
for the existing mock style; `tests/ci_fix_drive.py` drives the fix loop).

- `_poll_for_ci_completion` default: `CI_PASSED` record at INFO.
- `_poll_for_ci_completion(..., log_level=OUTPUT)`: `CI_PASSED`, conclusion
  failure, `CI_NOT_CONFIGURED`, lookup `CI_API_ERROR` records at OUTPUT.
- `check_and_fix_ci` with a passing first poll: `CI_PASSED` at OUTPUT.
- `check_and_fix_ci` with one failing run, one fix, then a passing run:
  `CI fix attempt 1/…` at OUTPUT and the second poll's `CI_PASSED` at OUTPUT.
- `_wait_for_new_ci_run` raising lookup: `CI_API_ERROR` at OUTPUT.
- Heartbeat line stays INFO.

Update existing tests that assert these records' level, if any.
