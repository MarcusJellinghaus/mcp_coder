# Step 4 — `cycle.py::run_dispatch_cycle`; thin `execute_coordinator_run`

## LLM prompt

> Read `pr_info/steps/summary.md`, `.claude/knowledge_base/refactoring_principles.md` and this file. Implement step 4 only (steps 1–3 are done).
>
> Move the dispatch helpers from `cli/commands/coordinator/commands.py` into `workflows/coordinator/cycle.py` with `move_symbol`. Extract `run_dispatch_cycle(...) -> DispatchCycleResult` from `execute_coordinator_run`. Reduce `execute_coordinator_run` to: resolve args and config → one call → exit code.
>
> In the same commit, retarget the cli conftest fixtures, the patch strings (a second `_CYCLE` constant per file) and the logger filters, as listed below. No behaviour change, no assertion changes. Run all checks and make one commit.

## WHERE

- New: `src/mcp_coder/workflows/coordinator/cycle.py`
- `src/mcp_coder/cli/commands/coordinator/commands.py`
- `src/mcp_coder/workflows/coordinator/__init__.py` (exports)
- `tests/cli/commands/coordinator/`: `conftest.py`, `test_commands.py`, `test_commands_capacity_gate.py`, `test_commands_dispatch_order.py`, `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_commands_trust_gate.py`, `test_integration.py`

## WHAT

```python
# workflows/coordinator/cycle.py
from time import sleep  # module-level name so tests patch cycle.sleep only

class DispatchCycleResult(NamedTuple):
    """Outcome of one dispatch cycle."""
    started: int    # workflows started
    failed: bool    # fail-fast stop: label swap rate-limited, or a dispatch raised

def run_dispatch_cycle(
    repo_names: list[str],
    jenkins_client: JenkinsClient,
    *,
    force_refresh: bool,
    log_level: str,
    delay: int,
) -> DispatchCycleResult:
    """Collect the eligible issues of repo_names, then dispatch them in stage order.

    repo_names order is the sort tie-break. Rate limits propagate from anywhere;
    JenkinsError / ValueError propagate from collection, the re-check and the
    trust gate. Raised inside a dispatch they end the cycle with failed=True.
    """

# moved unchanged (move_symbol)
class _Repo(NamedTuple): ...
def _dispatch_sort_key(item: tuple[IssueData, _Repo]) -> tuple[int, int]: ...
_SKIPPED_TEMPLATES: tuple[tuple[BodyTrust, str], ...]
def _log_skipped_issues(skipped) -> None: ...
def _log_multiple_status_labels(repo_name: str, issues: list[IssueData]) -> None: ...
def _apply_escalations(issues, escalated) -> list[IssueData]: ...
def _collect_work(repo_names, force_refresh, jenkins_client, blocked) -> list[tuple[IssueData, _Repo]]: ...
def _recheck_after_delay(jenkins_client, pending, delay, blocked) -> None: ...
```

## HOW

1. `move_symbol(source_file="src/mcp_coder/cli/commands/coordinator/commands.py", symbol_names=["_Repo", "_dispatch_sort_key", "_SKIPPED_TEMPLATES", "_log_skipped_issues", "_log_multiple_status_labels", "_apply_escalations", "_collect_work", "_recheck_after_delay"], dest_file="src/mcp_coder/workflows/coordinator/cycle.py")`.
   - If rope errors, or can't move the group in one call, move them in dependency order (`_Repo` first). If it still fails, write one line to `pr_info/.blocked.txt` and stop.
2. `cycle.py` boilerplate:
   - module docstring
   - `logger = logging.getLogger(__name__)`
   - the `from time import sleep` line, with its comment naming `cycle.sleep`
3. Extract `run_dispatch_cycle`:
   - Cut from `execute_coordinator_run` the block from the "Step 4: Collect …" comment through the end of `finally: _log_skipped_issues(skipped)`. That is `blocked`, `_collect_work`, `sort`, `skipped` / `pending` / `started`, and the whole `try … finally`. Paste it into `run_dispatch_cycle`.
   - Only these edits inside it:
     - `args.force_refresh` → `force_refresh`, `args.log_level` → `log_level`.
     - Both `return 1` → `return DispatchCycleResult(started=started, failed=True)`.
     - After the `try/finally`: `return DispatchCycleResult(started=started, failed=False)`.
   - Everything else stays verbatim: the `raise_if_rate_limited` calls in both `except` blocks, "Failed processing issue", the cache update after STARTED and NOT_STARTED, and the comments.
4. `cycle.py` imports (relative, `...` = `mcp_coder`):
   - `copy`, `logging`, `NamedTuple`, `sleep`
   - `...jenkins_operations.client.JenkinsClient`, `...jenkins_operations.executor.find_waiting_build`
   - `...mcp_workspace_github`: `BodyTrust`, `BodyTrustResult`, `IssueBranchManager`, `IssueData`, `IssueManager`, `RepoIdentifier`, `get_all_cached_issues`, `update_issue_labels_in_cache`
   - `...utils.repo_config`: `load_repo_config`, `validate_repo_config`
   - `...utils.user_config.get_cache_refresh_minutes`
   - `...workflow_utils.issue_trust.evaluate_body_trust`
   - `...workflow_utils.rate_limit.raise_if_rate_limited`
   - `..pr_health`: `PR_CREATED_LABEL`, `check_pr_health`
   - `.core`: `DispatchResult`, `_filter_eligible_issues`, `dispatch_workflow`, `get_eligible_issues`, `stage_index`
   - `.workflow_constants.WORKFLOW_MAPPING`
5. `execute_coordinator_run` becomes:
   - The `log_command_startup` / `create_default_config` / `get_dispatch_delay_seconds` / repo-list / credentials / `JenkinsClient` code, unchanged.
   - Then:

     ```python
     result = run_dispatch_cycle(repo_names, jenkins_client,
                                 force_refresh=args.force_refresh,
                                 log_level=args.log_level, delay=delay)
     if result.failed:
         return 1
     logger.log(OUTPUT, "Finished dispatching eligible issues: %d workflow(s) started", result.started)
     return 0
     ```

   - All four `except` blocks are unchanged.
6. `commands.py` imports after the move, exactly what remains used:
   - `argparse`, `logging`
   - `JenkinsClient`, `JenkinsError`, `get_jenkins_credentials`
   - `GitHubRateLimitError` (from `mcp_workspace_github`)
   - `OUTPUT`
   - `create_default_config`, `get_config_file_path`, `get_dispatch_delay_seconds`, `load_config`
   - `as_rate_limit`, `log_rate_limit_stop`
   - `log_command_startup`
   - `start_test_job` from `....workflows.coordinator.dry_run`
   - `run_dispatch_cycle` from `....workflows.coordinator.cycle`

   Required: no `IssueManager`, `get_all_cached_issues`, `dispatch_workflow`, `evaluate_body_trust`, `check_pr_health`, `sleep`, `copy` or `NamedTuple`. Fix the module docstring if a name in it is stale.
7. `workflows/coordinator/__init__.py`: add `from .cycle import DispatchCycleResult, run_dispatch_cycle` and both names to `__all__`.

## Tests (retarget only, same commit)

Constants: `_CYCLE = "mcp_coder.workflows.coordinator.cycle"`.

**`conftest.py`** (only these three fixtures; `_no_untrusted_launch_keys` belongs to #1564):
- `_trusted_issue_bodies` → `"mcp_coder.workflows.coordinator.cycle.evaluate_body_trust"`
- `_no_dispatch_sleep` → `"mcp_coder.workflows.coordinator.cycle.sleep"`
- `_no_pr_health` → `"mcp_coder.workflows.coordinator.cycle.check_pr_health"`
- `_dispatch_delay` keeps `commands.get_dispatch_delay_seconds`.
- Update the fixtures' docstrings: "commands module" → "cycle module".

**Every file patching `commands`:** move these names to `_CYCLE`:
- `load_repo_config`, `validate_repo_config`, `get_cache_refresh_minutes`
- `IssueManager`, `IssueBranchManager`
- `get_all_cached_issues`, `get_eligible_issues`, `_filter_eligible_issues`
- `dispatch_workflow`, `update_issue_labels_in_cache`

These stay on `_COMMANDS`: `create_default_config`, `load_config`, `get_jenkins_credentials`, `JenkinsClient`, `get_dispatch_delay_seconds`.

- `test_commands.py`: the decorator strings in `TestExecuteCoordinatorRun` and the `with patch(...)` block in `TestExecuteCoordinatorRunRateLimit`.
- `test_integration.py`: its literal `commands.` decorator strings. Add `_COMMANDS` / `_CYCLE` constants, or rewrite the literals, whichever is shorter.
- `test_commands_capacity_gate.py`, `test_commands_dispatch_order.py`, `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_commands_trust_gate.py`: the `env` / `mocks` / `run` fixtures.

**Imports:**
- `test_commands_capacity_gate.py`: `_collect_work`, `_recheck_after_delay`, `_Repo` from `mcp_coder.workflows.coordinator.cycle`.
- `test_commands_dispatch_order.py`: `_collect_work` from `mcp_coder.workflows.coordinator.cycle`.

**Logger filters, split per assertion:**
- `test_commands.py`, `TestExecuteCoordinatorRun` (~line 359, dispatch raises `JenkinsError` → "Failed processing issue"): add `CYCLE_LOGGER = "mcp_coder.workflows.coordinator.cycle"` and filter on it. Line ~179 (`execute_coordinator_test`, "Unexpected error") keeps `COMMANDS_LOGGER`.
- `test_commands_pr_health.py`: `_error_messages` filters on `_CYCLE`, and every `caplog.at_level(logging.ERROR, logger=_COMMANDS)` becomes `logger=_CYCLE` (the "multiple status labels" lines). Otherwise the `test_no_error_*` tests pass vacuously.
- `test_commands_capacity_gate.py`: `_error_messages` keeps `_COMMANDS`. Its lines (delay `ValueError`, gate / re-check `JenkinsError`) are written by the CLI's `except` blocks.

## ALGORITHM

```
blocked = set(); work = _collect_work(repo_names, force_refresh, client, blocked); work.sort(_dispatch_sort_key)
for issue, repo in work (try/finally: _log_skipped_issues):
    skip blocked job / no workflow label; if pending: _recheck_after_delay; skip if now blocked
    trust gate (skip + remember untrusted); result = dispatch_workflow(...)
    LABEL_RATE_LIMITED -> return (started, failed=True); STARTED -> pending, started += 1
    update_issue_labels_in_cache(old -> next_label); except: rate limit re-raised, else "Failed processing" -> failed=True
return DispatchCycleResult(started, failed=False)
```

## DATA

`DispatchCycleResult(started: int, failed: bool)`. The CLI maps it as: `failed` → exit 1; otherwise "Finished dispatching …" and exit 0.

## Verify

- Run all checks. The test count is unchanged. `cycle.py` is about 450 lines, `commands.py` about 230 (limit 750).
- Search `tests` for `cli.commands.coordinator.commands.(evaluate_body_trust|sleep|check_pr_health|IssueManager|dispatch_workflow|get_all_cached_issues|load_repo_config|update_issue_labels_in_cache|find_waiting_build|_collect_work)`. Expect no matches. A patch on a name `commands.py` no longer has fails loudly, which helps.
- Silent no-op check: temporarily point `_trusted_issue_bodies` back at `commands.evaluate_body_trust` and confirm the run errors (attribute missing); undo.
- Commit message: `refactor(coordinator): extract run_dispatch_cycle into workflows/coordinator/cycle`.
