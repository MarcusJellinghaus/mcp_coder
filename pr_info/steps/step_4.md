# Step 4 — Remaining shared phases: label, failure comment, check gate, LLM rebase, `check branch-status` CI wait

## LLM prompt

> Read `pr_info/steps/summary.md` (phase catalogue, wrapping rule) and implement
> `pr_info/steps/step_4.md`. Tests first, then the wraps. Use the MCP tools only.
> Run mypy, ruff, the targeted pytest for the new test file and the existing
> tests of the touched modules (unit filter from CLAUDE.md), `check_file_size`
> and the formatter. This step is one commit.

## WHERE

- `src/mcp_coder/workflow_utils/label_transitions.py`
- `src/mcp_coder/workflow_utils/failure_handling.py`
- `src/mcp_coder/workflows/implement/check_loop.py`
- `src/mcp_coder/workflows/rebase_automated.py`
- `src/mcp_coder/cli/commands/check_branch_status.py`
- New: `tests/workflow_utils/test_phase_lines_shared.py`

## WHAT / HOW

Decorators:

```python
# label_transitions.py
@log_phase("label")
def apply_final_label(target, from_label_id, to_label_id, issue_number=None) -> int: ...

# failure_handling.py  (the two functions do not call each other)
@log_phase("failure_comment")
def handle_workflow_failure(...) -> None: ...
@log_phase("failure_comment")
def post_issue_comment(target, issue_number, body) -> None: ...

# implement/check_loop.py — one phase per check group / test group
@log_phase("check_gate")
def _run_group(loaded, project_dir, requests, level) -> str | None: ...
```

`rebase_automated.py::rebase_with_llm_fallback` — `with` block, opened only
after the early returns (git-only outcome not in `_LLM_TRIGGER_REASONS`, and
the `_mcp_coder_dir_problem` return), so no `rebase_llm` line appears when no
LLM ran:

```python
outcome = _attempt_rebase_and_push(project_dir)
if outcome.reason not in _LLM_TRIGGER_REASONS:
    return outcome
problem = _mcp_coder_dir_problem(project_dir)
if problem:
    ...
    return replace(outcome, llm_detail=problem)
with log_phase("rebase_llm"):
    ...  # existing code from the "Git-only rebase ended with" OUTPUT line to the end, re-indented
```

`check_branch_status.py::_poll_ci` (async) — `with` inside the coroutine,
around its whole body (both the `llm_mode` and the human branch):

```python
async def _poll_ci(project_dir, ci_timeout, llm_mode) -> BranchStatusPollResult:
    with log_phase("ci_wait"):
        ...  # existing body re-indented
```

Never decorate the `async def` itself. Import in each file:
`from mcp_coder.workflow_utils.phase_log import log_phase` (cli → workflow_utils
is an allowed dependency).

## ALGORITHM

None beyond the wraps.

## DATA

Unchanged return values and exceptions.

## Tests (`tests/workflow_utils/test_phase_lines_shared.py`) — write first

Use the `phase_lines` fixture. Real functions, externals mocked (patterns from
`test_final_label.py`, `test_failure_handling.py`, the implement check-loop
tests, the rebase-automated tests under `tests/workflows/rebase/`, and the
`check_branch_status` tests under `tests/cli/commands/`).

1. `apply_final_label` with `IssueManager` / `update_workflow_label` patched to
   succeed → one `label` pair, `ok`.
2. `handle_workflow_failure` with `IssueManager` patched → one
   `failure_comment` pair; `post_issue_comment` → one pair.
3. `_run_group` with `run_request` patched to an `ok` result → one
   `check_gate` pair; with an `error` result → `_CheckAbort` raised and
   `status=error`.
4. `rebase_with_llm_fallback` with `_attempt_rebase_and_push` (patched in
   `mcp_coder.workflows.rebase_automated`) returning reason `ok` → no
   `rebase_llm` line.
5. Same with reason `conflict`, `_mcp_coder_dir_problem` → a problem string →
   no `rebase_llm` line.
6. Same with reason `conflict`, `_mcp_coder_dir_problem` → None,
   `rebase_settings_file` and `run_rebase_workflow` patched (the latter
   raising) → exactly one `rebase_llm` pair, `status=ok` (the crash is caught
   inside).
7. `asyncio.run(_poll_ci(tmp_path, 5, llm_mode=True))` with `poll_branch_status`
   patched as an `AsyncMock` → one `ci_wait` pair; same for `llm_mode=False`.

## Checks

mypy, ruff, pytest for the new file plus `tests/workflow_utils/`,
`tests/workflows/rebase/`, the implement check-loop tests and the
`check_branch_status` tests (unit filter), `check_file_size`, formatter.
