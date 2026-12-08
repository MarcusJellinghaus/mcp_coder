# Step 1 — Route all CLI waits through `poll_branch_status`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) for issue #1614. TDD: first rewrite and add the tests listed under **Tests**, then change the shim and `check_branch_status.py` until they pass. Follow the issue's exit-code table and the "Behaviour changes to accept". Do not touch `docs/` (that is step 2) or `pr_info/TASK_TRACKER.md`. Run pylint, mypy, pytest (unit markers, `-n auto`), lint-imports, tach, vulture and ruff; run the formatter; commit once.

## Precondition

`from mcp_workspace.checks.branch_status_polling import poll_branch_status, BranchStatusPollResult` must import in the project env. If it fails, write one line to `pr_info/.blocked.txt` (e.g. `mcp_workspace in .venv lacks poll_branch_status — refresh the env`) and stop. Do not add a local fallback.

## WHERE

- `src/mcp_coder/checks/branch_status.py`
- `src/mcp_coder/cli/commands/check_branch_status.py`
- `tests/cli/commands/test_check_branch_status_ci_waiting.py`
- `tests/cli/commands/test_check_branch_status_pr_waiting.py`
- `tests/cli/commands/test_check_branch_status.py`

## WHAT

### Shim (`checks/branch_status.py`)

Add, and list both names in `__all__`:

```python
from mcp_workspace.checks.branch_status_polling import (
    BranchStatusPollResult,
    poll_branch_status,
)
```

### Command module (`cli/commands/check_branch_status.py`)

Imports:
- Add `asyncio`, `from typing import Any`, and `BranchStatusPollResult` and `poll_branch_status` from `...checks.branch_status`.
- Remove `time`, `CIResultsManager`, `CIStatusData` and `PullRequestManager`; keep `get_github_token`.

Delete `_wait_for_ci_completion` and the inline PR loop, including the "Multiple PRs" warning, the `pr_number` / `pr_url` / `pr_found` locals, the inner CI `try/except → 2`, and the comments that refer to them.

New module constants and helpers:

```python
_HEARTBEAT_INTERVAL = 60  # seconds between "still waiting" lines
_NO_PR_MSG = "No PR found for branch '%s' within timeout (%ds)."

def _pr_wait_outcome(
    result: BranchStatusPollResult, branch: str, pr_timeout: int
) -> int | None: ...

async def _ci_heartbeat(ci_timeout: int) -> None: ...

async def _poll_ci(
    project_dir: Path, ci_timeout: int, llm_mode: bool
) -> BranchStatusPollResult: ...
```

## ALGORITHM

`_pr_wait_outcome` (pure apart from logging at `OUTPUT`):
```
r = result.report
if r.pr_found is True:  log "PR #%s found (%s). Proceeding with branch-status check."; return None
if r.pr_found is None:  log "Could not look up a PR for branch '%s'."; return 2
if result.wait_context is None: log "Branch '%s' is not on origin. Push first."; return 2
log _NO_PR_MSG % (branch, pr_timeout); return 1
```

`_ci_heartbeat`:
```
for elapsed in range(_HEARTBEAT_INTERVAL, ci_timeout, _HEARTBEAT_INTERVAL):
    await asyncio.sleep(_HEARTBEAT_INTERVAL)
    logger.log(OUTPUT, "Still waiting for CI... (%ds elapsed)", elapsed)
```

`_poll_ci`:
```
if llm_mode: return await poll_branch_status(project_dir, ci_timeout=ci_timeout, pr_timeout=0)
logger.log(OUTPUT, "Waiting for CI completion (timeout: %ds)...", ci_timeout)
ticker = asyncio.create_task(_ci_heartbeat(ci_timeout))
try: return await poll_branch_status(project_dir, ci_timeout=ci_timeout, pr_timeout=0)
finally: ticker.cancel()
```

`execute_check_branch_status`, after the existing `current_branch` guard. The rest of the function is unchanged.
```
report: BranchStatusReport | None = None
ci_poll: BranchStatusPollResult | None = None
if getattr(args, "wait_for_pr", False):
    token guard (unchanged) → 2 ; tracking guard (unchanged) → 2
    log "Waiting for PR creation on branch '%s' (timeout: %ds)..."  (unchanged)
    if args.pr_timeout == 0: log _NO_PR_MSG; return 1          # poller not called
    pr_poll = asyncio.run(poll_branch_status(project_dir, pr_timeout=args.pr_timeout, ci_timeout=0))
    code = _pr_wait_outcome(pr_poll, current_branch, args.pr_timeout)
    if code is not None: return code
    report = pr_poll.report
if args.ci_timeout > 0 and get_github_token() is not None:
    ci_poll = asyncio.run(_poll_ci(project_dir, args.ci_timeout, args.llm_truncate))
    report = ci_poll.report
elif report is None:
    report = collect_branch_status(project_dir)
fmt_kwargs: dict[str, Any] = {"fail_on_reviews": fail_on_reviews}
if ci_poll is not None and ci_poll.wait_context is not None:
    fmt_kwargs["wait_context"] = ci_poll.wait_context
output = report.format_for_llm(**fmt_kwargs) if args.llm_truncate else report.format_for_human(**fmt_kwargs)
```

Keep `args.pr_timeout` reads inside the `--wait-for-pr` branch, and keep the `getattr` reads: tests build `Namespace` objects without `wait_for_pr`, `pr_timeout` or `settings`. Exceptions from `asyncio.run` fall through to the existing outer `except` → 2.

## DATA

- `BranchStatusPollResult(report: BranchStatusReport, wait_context: WaitContext | None)`: a frozen upstream dataclass. `wait_context is None` means no wait ran: no current branch, no local `origin/<branch>` ref, or no timeout > 0.
- `_pr_wait_outcome` returns `None` (continue), `1` (no PR by the timeout) or `2` (lookup failed, or the branch is not on origin).
- `_poll_ci` returns the CI call's `BranchStatusPollResult`.

## Tests

Shared pattern: patch `mcp_coder.cli.commands.check_branch_status.poll_branch_status` (an `async def`, so the patch is an `AsyncMock`) with `return_value=BranchStatusPollResult(report, ctx)`. Assert with `assert_awaited_once_with(...)`, or via `await_args.kwargs["ci_timeout"]` / `["pr_timeout"]`. Use a small module-level helper per file to build the result (`WaitContext` imported from `mcp_workspace.checks.branch_status_rendering` in tests is fine, or `Mock()`). Also patch `resolve_project_dir`, `get_current_branch_name` and `get_github_token` as today, and `has_remote_tracking_branch` on PR paths.

### `test_check_branch_status_ci_waiting.py` (rewrite the whole file)

Delete all `_wait_for_ci_completion` tests. Add:
- `_ci_heartbeat(180)` with `asyncio.sleep` patched to `AsyncMock` (`patch.object(asyncio, "sleep", AsyncMock())`, run via `asyncio.run`) → `OUTPUT` lines for 60 s and 120 s only.
- `_ci_heartbeat(60)` → no lines.
- `_poll_ci(..., llm_mode=False)` with `ci_timeout=180` (must be larger than `_HEARTBEAT_INTERVAL`: with `ci_timeout <= 60` the ticker's `range` is empty, it finishes on its own and the check below passes even without `ticker.cancel()`) and a poller whose async `side_effect` runs `await asyncio.sleep(0)` before returning the result, so the ticker task starts and is still waiting in `asyncio.sleep(60)` when the poll returns → start line logged, no "Still waiting" line, poller awaited with `ci_timeout=180, pr_timeout=0`. Run `_poll_ci` inside a wrapper coroutine that, after it returns, awaits `asyncio.sleep(0)` once and asserts every task other than `asyncio.current_task()` is done (fails if `finally: ticker.cancel()` is removed, since `asyncio.run` would otherwise cancel the ticker silently at shutdown).
- `_poll_ci(..., llm_mode=True)` → no `OUTPUT` records.
- Execute with `ci_timeout=180` and a token → poller awaited once with `ci_timeout=180, pr_timeout=0`; `collect_branch_status` not called; exit codes by report CI status: PASSED → 0, FAILED → 1, PENDING (timed out) → 0, UNKNOWN (poll errors) → 2.
- Execute with a CI wait and a non-`None` wait context → `format_for_human` receives `wait_context=ctx` (patch.object with `autospec`, as in `TestReportFormatterWiring`).
- Execute with a CI wait and `wait_context=None` → formatter kwargs are `{"fail_on_reviews": ...}` only.
- Poller raises `RuntimeError` (manager construction fails) → exit 2.

### `test_check_branch_status_pr_waiting.py`

- Keep `TestWaitForPrParserArgs`, `TestHasRemoteTrackingBranch`, `test_wait_for_pr_no_remote_tracking`, `TestCIPendingHint` (except as noted), `TestNoPRWaitingSkipsPolling` (swap the `PullRequestManager` patch for "poller not awaited"), and `TestReportFormatterWiring` unchanged.
- Delete the `time` / `PullRequestManager` tests, including `test_wait_for_pr_multiple_prs_warning`.
- `test_no_ci_hint_when_timeout_nonzero`: patch the poller (PENDING report) and `get_github_token`, instead of `CIResultsManager` / `_wait_for_ci_completion`.
- Add `_pr_wait_outcome` unit tests (no asyncio), one per branch:
  - `pr_found=True` → `None` + "PR #42 found";
  - `pr_found=None` → 2;
  - `pr_found=False` and `wait_context=None` → 2 + "Push first";
  - `pr_found=False` with a context → 1 + "No PR found".
- Add execute tests:
  - PR found → 0, poller awaited once with `pr_timeout=600, ci_timeout=0`, `collect_branch_status` not called (report reused), formatter kwargs without `wait_context`;
  - no PR → 1 and no report printed;
  - `pr_found=None` → 2;
  - no origin ref → 2;
  - `pr_timeout=0` → 1, poller not awaited;
  - `--wait-for-pr` plus `ci_timeout=180` → two awaits (first `pr_timeout=600, ci_timeout=0`, then `ci_timeout=180, pr_timeout=0`), and the formatter gets the second call's wait context.

### `test_check_branch_status.py`

- `test_missing_token_ci_timeout_skips_wait_returns_2`: drop the `_wait_for_ci_completion` / `CIResultsManager` patches; patch the poller and assert it was not awaited and `collect_branch_status` was called once.
- `test_missing_token_wait_for_pr_returns_2_with_hint` and `..._hint_survives_unicode_error`: replace the `PullRequestManager` patch with the poller patch; assert it was not awaited.

## Done when

- `grep` finds none of `_wait_for_ci_completion`, `PullRequestManager`, `CIResultsManager` or `time.` in `check_branch_status.py`.
- All checks listed in the prompt pass, and there is one commit.
