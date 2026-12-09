# Step 1 — Move the CI polling code to `ci_polling.py` and retarget the tests

## LLM prompt
> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) exactly. It is a pure move: follow `.claude/knowledge_base/refactoring_principles.md` and the "Cross-cutting" fix-up in epic #1629. Make only the edits listed here. Produce exactly one commit.

## Why one commit
Once `ci.py` drops `import time`, every `mcp_coder.workflow_steps.ci.time.sleep` patch target raises `AttributeError`. There is no working state between the source move and the test retargeting, so both go into this step.

## TDD adaptation (pure move)
There is no new behaviour, so no new tests. The existing tests are the safety net. First retarget the tests to the new module (part A). They fail, because `ci_polling` does not exist yet. Then move the source (part B), and the same tests pass again.

## WHERE
- New: `src/mcp_coder/workflow_steps/ci_polling.py`
- Source: `src/mcp_coder/workflow_steps/ci.py`
- Consumers (`move_symbol` updates them): `src/mcp_coder/workflow_steps/merge.py`, `src/mcp_coder/workflows/create_pr/post_creation.py`, `tests/workflows/implement/test_output_lines.py`, `tests/workflow_steps/test_ci_errors.py`, `tests/workflow_steps/test_ci.py`
- Tests to retarget by hand: see part A

## WHAT (symbols moved, signatures unchanged)
```python
# src/mcp_coder/workflow_steps/ci_polling.py
def _short_sha(sha: str) -> str: ...

@log_phase("ci_wait")
def _poll_for_ci_completion(
    ci_manager: CIResultsManager,
    branch: str,
    expected_sha: str | None = None,
    log_level: int = logging.INFO,
) -> tuple[CIStatusData | None, bool]: ...

def _wait_for_new_ci_run(
    ci_manager: CIResultsManager, branch: str, previous_run_ids: set[int]
) -> tuple[CIStatusData | None, bool]: ...
```
`ci.py` keeps `logger`, `CIFixConfig`, `_run_ci_analysis`, `_run_ci_fix`, `_run_ci_analysis_and_fix` and `check_and_fix_ci`, unchanged.

## HOW
### Part A: retarget the tests (hand edits)
1. `time.sleep` patch targets: 38 in total. Use one `edit_file(replace_all=True)` per file, replacing `"mcp_coder.workflow_steps.ci.time.sleep"` with `"mcp_coder.workflow_steps.ci_polling.time.sleep"`:
   - `tests/workflow_steps/test_ci.py` (21)
   - `tests/workflow_steps/test_ci_check_and_fix.py` (6)
   - `tests/workflow_steps/test_ci_errors.py` (6)
   - `tests/ci_fix_drive.py` (1)
   - `tests/workflow_steps/test_ci_log_levels.py` (1, in `_manager`)
2. Two files build the target from `_CI`. Replace `patch(f"{_CI}.time.sleep")` with `patch("mcp_coder.workflow_steps.ci_polling.time.sleep")`. Leave their other `_CI` patches alone; those names stay in `ci`.
   - `tests/workflows/implement/test_output_lines.py` (1)
   - `tests/workflow_steps/test_phase_lines_commit_ci.py` (2)
3. `tests/workflows/review/test_core_flush_ci.py`:
   - Add `from mcp_coder.workflow_steps import ci_polling`.
   - Change `monkeypatch.setattr(ci, "time", SimpleNamespace(...))` to `monkeypatch.setattr(ci_polling, "time", SimpleNamespace(...))`.
   - Leave the `ci.CIResultsManager` / `ci.check_and_fix_ci` uses as they are.
4. `tests/workflow_steps/test_ci.py`: change the 5 × `logger="mcp_coder.workflow_steps.ci"` (all in `TestPollForCiCompletionHeartbeat`) to `logger="mcp_coder.workflow_steps.ci_polling"`.
5. `tests/workflow_steps/test_ci_log_levels.py`: change `_LOGGER = "mcp_coder.workflow_steps.ci"` to `_LOGGER = "mcp_coder.workflow_steps"`. `TestCheckAndFixCi` asserts records from both `ci` and `ci_polling`; the parent logger catches both. Leave the module docstring as it is.
6. `tests/workflow_steps/test_ci_errors.py`, first docstring line: change `workflow_steps/ci.py` to `workflow_steps/ci_polling.py`. Change the name only.

Leave these as they are:
- Every other `patch`/`setattr` on `ci` (`prompt_llm`, `store_session`, `get_prompt*`, `resolve_prompt_slots`, `llm_permissions`, `run_formatters`, `commit_changes`, `push_changes`, `CIResultsManager`, `get_latest_commit_sha`, `prepare_llm_environment`, `get_branch_name_for_logging`, `_run_ci_analysis_and_fix`).
- Consumer-namespace patches (`workflow_steps.merge._poll_for_ci_completion`, `workflows.create_pr.post_creation._poll_for_ci_completion`).

### Part B: move the source
1. Dry run: `mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/workflow_steps/ci.py", symbol_names=["_short_sha", "_poll_for_ci_completion", "_wait_for_new_ci_run"], dest_file="src/mcp_coder/workflow_steps/ci_polling.py", dry_run=True)`. Check that `@log_phase("ci_wait")` moves with `_poll_for_ci_completion`. If it does not, write one line to `pr_info/.blocked.txt` and stop.
2. Run the same call without `dry_run`.
3. Fix up `ci_polling.py` (epic #1629 "Cross-cutting"):
   - Add a module docstring, e.g. `"""Poll GitHub for the CI result of a branch, or for a new CI run after a push."""`.
   - Add `logger = logging.getLogger(__name__)` below the imports.
   - Remove any import of `logger` (or anything else) from `ci`. `ci_polling` must not import `ci`.
   - Imports, in `ci.py`'s style:
     - `import logging`, `import time`
     - `from mcp_coder.mcp_workspace_github import CIResultsManager, CIStatusData`
     - `from mcp_coder.utils.log_utils import OUTPUT`
     - `from mcp_coder.workflow_utils.phase_log import log_phase`
     - `from .ci_errors import _classify_ci_exception`
     - `from .constants import (CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS, CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS, CI_MAX_POLL_ATTEMPTS, CI_NEW_RUN_MAX_POLL_ATTEMPTS, CI_NEW_RUN_POLL_INTERVAL_SECONDS, CI_POLL_INTERVAL_SECONDS)`
   - Same-package imports are relative; everything else is absolute.
4. Fix up `ci.py`:
   - Add `from .ci_polling import _poll_for_ci_completion, _short_sha, _wait_for_new_ci_run`.
   - Turn any `ci_polling.<name>(...)` call sites the tool wrote back into plain `<name>(...)`.
   - Keep `logging`, `OUTPUT`, `CIResultsManager`, `CIStatusData`, `log_phase` and `CI_MAX_FIX_ATTEMPTS`.
5. Consumers: in `merge.py`, `post_creation.py`, `tests/workflows/implement/test_output_lines.py`, `tests/workflow_steps/test_ci_errors.py` and `tests/workflow_steps/test_ci.py`, the import must be a plain `from mcp_coder.workflow_steps.ci_polling import <name>`. Turn module-qualified call sites back into plain names.
   - `ci._poll_for_ci_completion` / `ci._wait_for_new_ci_run` in `test_ci_log_levels.py` and `test_phase_lines_commit_ci.py`: accept whatever `move_symbol` leaves, `ci.…` or `ci_polling.…`. Both resolve.
6. Remove unused imports: `mcp__mcp-tools-py__run_ruff_fix(select=["F401"])`. This removes `import time`, `_classify_ci_exception` and the poll constants from `ci.py`.

## ALGORITHM (edit procedure)
```
retarget tests: replace_all time.sleep targets; _CI sleeps; setattr(ci_polling,"time"); logger names
move_symbol dry run -> check decorator -> move_symbol
fix up ci_polling.py (docstring, own logger, imports) and ci.py (import from .ci_polling)
ruff_fix F401
search "workflow_steps\.ci\.time|\{_CI\}\.time|ci, \"time\"" in **/*.py -> must be empty; "^import time" absent in ci.py
run checks
```

## DATA
No data structures change. `_poll_for_ci_completion` and `_wait_for_new_ci_run` still return `tuple[CIStatusData | None, bool]`, and `_short_sha` still returns `str`.

## Checks (all must pass before the commit)
1. `mcp__mcp-workspace__search_files(pattern="workflow_steps\\.ci\\.time|\\{_CI\\}\\.time|setattr\\(ci, \"time\"", glob="**/*.py")` returns no matches. `src/mcp_coder/workflow_steps/ci.py` has no `import time`.
2. The 3 `TestCIPhases` tests pass. They guard the `ci_wait` decorator: `run_pytest_check(markers=[<unit filter>], extra_args=["tests/workflow_steps/test_phase_lines_commit_ci.py::TestCIPhases"])`.
3. Targeted unit tests, with the unit filter from CLAUDE.md:
   - `tests/workflow_steps/test_ci.py`
   - `tests/workflow_steps/test_ci_errors.py`
   - `tests/workflow_steps/test_ci_check_and_fix.py`
   - `tests/workflow_steps/test_ci_log_levels.py`
   - `tests/workflow_steps/test_ci_fix_loop.py`
   - `tests/workflow_steps/test_phase_lines_commit_ci.py`
   - `tests/workflows/implement/test_output_lines.py`
   - `tests/workflows/review/test_core_flush_ci.py`
   - `tests/workflows/fix_ci/test_output_lines.py`
   - `tests/workflows/create_pr/test_post_creation.py`
   - `tests/workflow_steps/test_merge_alerts.py`
   - `tests/workflow_steps/test_merge_helpers.py`
   - `tests/workflow_steps/test_merge.py`
   - `tests/workflow_steps/test_merge_reasons.py`
   - `tests/workflow_steps/test_merge_repo_url.py`
   - `tests/workflow_steps/test_phase_lines_rebase_merge.py`
   - `tests/cli/commands/test_check_branch_status_auto_fixes.py`
   - `tests/workflows/fix_ci/test_core.py`
4. `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`, `mcp__mcp-tools-py__run_lint_imports_check`, `mcp__mcp-tools-py__run_tach_check`.
5. `mcp__mcp-tools-py__run_format_code`, then commit.

## Commit message
`refactor(ci): move CI polling to workflow_steps/ci_polling.py`
