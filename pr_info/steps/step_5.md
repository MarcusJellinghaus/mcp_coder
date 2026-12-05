# Step 5 — Cycle API for the hub: `records`, `stop`, `_wait`, `stopped`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file. Implement step 5 only (steps 1–4 are done). Use TDD:
>
> 1. Write `tests/workflows/coordinator/conftest.py` and `tests/workflows/coordinator/test_cycle.py`; they fail.
> 2. Add `DispatchRecord`, `_wait`, the `records` / `stop` parameters and `DispatchCycleResult.stopped` to `workflows/coordinator/cycle.py`.
>
> Change no existing test assertion and keep the cache update after STARTED and NOT_STARTED. Never wait on a real `stop.wait(15)` in tests. Run all checks and make one commit.

## WHERE

- `src/mcp_coder/workflows/coordinator/cycle.py`
- `src/mcp_coder/workflows/coordinator/__init__.py` (export `DispatchRecord`)
- New: `tests/workflows/coordinator/conftest.py`, `tests/workflows/coordinator/test_cycle.py`
- `vulture_whitelist.py` only if vulture flags something the tests don't read

## WHAT

```python
class DispatchRecord(NamedTuple):
    """One dispatch_workflow return, for the hub's per-dispatch log line."""
    kind: Literal["dispatch"]     # later steps add park / lock-skip kinds
    repo: str                     # repository full name, owner/repo
    issue: int                    # issue number
    result: DispatchResult

class DispatchCycleResult(NamedTuple):
    started: int
    failed: bool
    stopped: bool = False         # cycle ended early by stop

def _wait(delay: int, stop: threading.Event | None) -> bool:
    """Wait delay seconds, or until stop is set. Returns True if stop is set."""

def _recheck_after_delay(jenkins_client, pending, delay, blocked,
                         stop: threading.Event | None = None) -> None: ...

def run_dispatch_cycle(repo_names, jenkins_client, *, force_refresh, log_level, delay,
                       stop: threading.Event | None = None,
                       records: list[DispatchRecord] | None = None) -> DispatchCycleResult: ...
```

## HOW

- `import threading` (type only, but plain import is fine) and `from typing import Literal, NamedTuple`.
- `_wait`: `if stop is None: sleep(delay); return False` / `return stop.wait(delay)`. It calls `sleep` with exactly one argument: existing fixtures use `side_effect = lambda s: …`. The patch point stays `cycle.sleep`.
- `_recheck_after_delay`: replace `sleep(delay)` with `if _wait(delay, stop): return`. `stop` is the optional last parameter, because existing tests call it positionally with four arguments.
- `run_dispatch_cycle`:
  - Add a local `stopped = False`.
  - At the top of the `for` body: `if stop is not None and stop.is_set(): stopped = True; break`.
  - Right after `_recheck_after_delay(jenkins_client, pending, delay, blocked, stop)` and `pending = None`: the same check-and-break, before the `blocked` check.
  - Right after `result = dispatch_workflow(...)` returns (before the `STARTED_LABEL_RATE_LIMITED` check and the cache update): `if records is not None: records.append(DispatchRecord("dispatch", repo.repo_identifier.full_name, issue["number"], result))`.
  - The final return is `DispatchCycleResult(started=started, failed=False, stopped=stopped)`. The fail-fast returns are unchanged (`stopped` defaults to False).
- `_collect_work` is not interruptible: no change. A dispatch in progress completes its label write.
- `__init__.py`: export `DispatchRecord`.
- No `.dispatch(` call syntax anywhere in new code.

## ALGORITHM

```
for issue, repo in work:
    if stop set: stopped = True; break
    ... (blocked / label skip)
    if pending: _recheck_after_delay(..., stop)   # _wait -> True => return before find_waiting_build
                pending = None; if stop set: stopped = True; break
    ... trust gate; result = dispatch_workflow(...); records.append(DispatchRecord(...)) if records is not None
    ... unchanged (fail-fast, started, cache update)
```

## Tests (write first)

**`tests/workflows/coordinator/conftest.py`**: autouse fixtures with the same names as the CLI conftest, so vulture's name-based whitelist and usage already cover them:
- `_trusted_issue_bodies`: patch `mcp_coder.workflows.coordinator.cycle.evaluate_body_trust`, returning TRUSTED.
- `_no_dispatch_sleep`: patch `…cycle.sleep`.
- `_no_pr_health`: patch `…cycle.check_pr_health`, returning `{}`.

Don't import from `tests.cli` (`test_module_independence`).

**`tests/workflows/coordinator/test_cycle.py`** uses a local fixture `env` (fake client and patched GitHub side):
- `patch(f"{_CYCLE}.load_repo_config")` returning a valid config with `repo_url="https://github.com/user/repo_a.git"`, `executor_job_path="Jobs/A"`, `github_credentials_id`, `executor_os="linux"`
- `validate_repo_config`, `get_cache_refresh_minutes` (1440), `IssueManager`, `IssueBranchManager`
- `get_all_cached_issues` returning open issues labelled `status-05:plan-ready` (`tests.github_factories.make_issue_data`)
- `dispatch_workflow`, `update_issue_labels_in_cache`
- a `MagicMock` Jenkins client: `get_job_url` returns a fixed URL, `get_recent_builds` returns `[]`

Call `run_dispatch_cycle(["repo_a"], client, force_refresh=False, log_level="INFO", delay=0, ...)`.

Records:
- `test_records_one_per_dispatch_return`: dispatch returns STARTED then NOT_STARTED. `records == [DispatchRecord("dispatch", "user/repo_a", 1, STARTED), DispatchRecord("dispatch", "user/repo_a", 2, NOT_STARTED)]`; read `kind`, `repo`, `issue`, `result` by attribute.
- `test_record_appended_before_cache_update`: the `update_issue_labels_in_cache` side effect captures `len(records)` → `[1]`.
- `test_records_kept_when_later_dispatch_raises_rate_limit`: the second dispatch raises `GitHubRateLimitError`. `pytest.raises` it, and `records` holds only the first record (the raising dispatch adds none).
- `test_records_kept_when_dispatch_raises_jenkins_error`: the second dispatch raises `JenkinsError`. The result has `failed=True`, and `records` holds the first record.
- `test_label_rate_limited_dispatch_is_recorded`: STARTED_LABEL_RATE_LIMITED gives `failed=True` and one record with that result.
- `test_skipped_issue_gets_no_record`, parametrized over both skip reasons. `records == []` and `dispatch_workflow` is not called in both cases:
  - untrusted author: `_trusted_issue_bodies.return_value` is UNTRUSTED.
  - no workflow label: `get_all_cached_issues` returns an open issue whose labels hold no `WORKFLOW_MAPPING` key. `_filter_eligible_issues` would drop that issue during collection, so patch `f"{_CYCLE}._filter_eligible_issues"` to return it unchanged; it then reaches the loop's "has no workflow label, skipping" branch.

Stop (a pre-set `Event`, `delay=0`, or a patched `_wait`; never a real 15 s wait):
- `test_stop_set_before_loop_dispatches_nothing`: a pre-set `Event` gives `stopped=True`, `started == 0`, and `dispatch_workflow` not called.
- `test_recheck_skips_find_waiting_build_when_stopped`: `_recheck_after_delay(client, pending, 15, blocked, stop=<set Event>)`. Then `client.get_recent_builds` is not called, `sleep` is not called, and `blocked` is unchanged.
- `test_stop_during_wait_skips_recheck_and_remaining_dispatches`: three issues, all STARTED. `patch(f"{_CYCLE}._wait", side_effect=lambda d, s: (s.set(), True)[1])`. Then `dispatch_workflow` is called once, `get_recent_builds` only during collection (1 call), and the result has `stopped=True, started == 1`.
- `test_no_stop_leaves_stopped_false`: `stop=None` gives `stopped=False`.
- `test_wait_without_stop_sleeps`: `_wait(15, None) is False` and `sleep` is called once with `15`.
- `test_wait_with_set_stop_returns_true_without_sleep`.

## DATA

- `DispatchRecord(kind="dispatch", repo="owner/repo", issue=int, result=DispatchResult)`.
- `DispatchCycleResult(started, failed, stopped=False)`.
- `records` is caller-owned and appended in dispatch order.

## Verify

- Run all checks. Every existing test passes unchanged, and the tests in `tests/cli/commands/coordinator/` still pass (the CLI never passes `stop` / `records`).
- vulture passes. Every `DispatchRecord` field and `stopped` is read in `test_cycle.py`. Whitelist only what vulture still reports.
- `cycle.py` < 750 lines.
- Commit message: `feat(coordinator): add records sink and stop event to run_dispatch_cycle`.
