# Step 3 — Shared phases in `workflow_steps/rebase.py`, `merge.py`, `pr_description.py`

## LLM prompt

> Read `pr_info/steps/summary.md` (phase catalogue, wrapping rule) and implement
> `pr_info/steps/step_3.md`. Tests first, then the decorators. Use the MCP tools
> only. Run mypy, ruff, the targeted pytest for `tests/workflow_steps/` (unit
> filter from CLAUDE.md), `check_file_size` and the formatter. This step is one
> commit.

## WHERE

- `src/mcp_coder/workflow_steps/rebase.py`
- `src/mcp_coder/workflow_steps/merge.py` (672 lines)
- `src/mcp_coder/workflow_steps/pr_description.py`
- New: `tests/workflow_steps/test_phase_lines_rebase_merge.py`

## WHAT / HOW

Decorators only (`from mcp_coder.workflow_utils.phase_log import log_phase`):

```python
# rebase.py
@log_phase("rebase")
def _attempt_rebase_and_push(project_dir: Path) -> RebaseOutcome: ...
@log_phase("mergeable_wait")
def _poll_mergeable_state(target: Target, branch_name: str) -> str | None: ...

# merge.py
@log_phase("code_scanning_wait")
def _wait_for_code_scanning(target: Target, pr_number: int, sha: str) -> str | None: ...
@log_phase("auto_merge")
def run_auto_merge(target: Target, branch: str, *, verified_sha: str | None = None) -> MergeOutcome: ...
@log_phase("issue_resolution")
def resolve_merge_issue_number(project_dir: Path, branch: str) -> int | None: ...

# pr_description.py
@log_phase("pr_description_refresh")
def refresh_pr_description(...): ...
```

Place `@log_phase` directly above `def` (below any existing decorator such as
`@log_function_call`, keeping that one outermost). Keep existing
`# pylint: disable=...` comments on the `def` line. Importers that bind these
names (`merge.py` imports `_attempt_rebase_and_push` / `_poll_mergeable_state`;
`create_pr/post_creation.py`, `fix_conflict/core.py`, the hub) get the wrapped
function automatically; do not wrap any call site.

`run_auto_merge` runs on hub worker threads too, where the line reads
`workflow=unknown` (documented in `log_phase`; nothing to do here).

## ALGORITHM

None.

## DATA

Unchanged return values and exceptions.

## Tests (`tests/workflow_steps/test_phase_lines_rebase_merge.py`) — write first

Use the `phase_lines` fixture; run the real functions with externals mocked,
reusing the patterns of `test_rebase.py`, `test_rebase_poll_mergeable.py`,
`test_merge.py`, `test_merge_alerts.py`, `test_merge_helpers.py`,
`test_pr_description.py`.

1. `_attempt_rebase_and_push` on a mocked "nothing to do / up to date" path →
   exactly one `rebase` pair, `ok`.
2. `_poll_mergeable_state` with a mocked PR manager returning a settled state →
   one `mergeable_wait` pair.
3. `_wait_for_code_scanning` with a mocked `CIResultsManager` returning a
   completed successful run on the sha → one `code_scanning_wait` pair.
4. `run_auto_merge` on the "no single PR" path (`find_pull_request_by_head`
   returns `[]`) → one `auto_merge` pair, `ok`.
5. `run_auto_merge` with a repo URL and `verified_sha=None` → `ValueError`,
   `auto_merge` end `status=error`.
6. `resolve_merge_issue_number(tmp_path, "main")` (no number in branch) → one
   `issue_resolution` pair, returns None.
7. `refresh_pr_description` on a mocked path (as in `test_pr_description.py`) →
   one `pr_description_refresh` pair.

## Checks

mypy, ruff, pytest `tests/workflow_steps/` (unit filter), `check_file_size`,
formatter.
