# Step 9 — fix-ci and fix-conflict workflow phases

## LLM prompt

> Read `pr_info/steps/summary.md` (per-workflow phases, status rules) and
> implement `pr_info/steps/step_9.md`. Tests first, then the wraps. Use the MCP
> tools only. Run mypy, ruff, the targeted pytest for `tests/workflows/fix_ci/`
> and `tests/workflows/fix_conflict/` (unit filter from CLAUDE.md),
> `check_file_size` and the formatter. This step is one commit.

## WHERE

- `src/mcp_coder/workflows/fix_ci/core.py`
- `src/mcp_coder/workflows/fix_conflict/core.py`
- New: `tests/workflows/fix_ci/test_phase_lines.py`
- New: `tests/workflows/fix_conflict/test_phase_lines.py`

## WHAT / HOW

### fix-ci (`run_fix_ci_workflow.body`)

```python
with log_phase("branch_lookup") as phase:
    branch = get_current_branch_name(project_dir)
    if branch is None:
        phase.fail()
if branch is None:
    logger.error("Could not determine current branch")
    return 1
...
try:
    with log_phase("ci_fix_flow") as phase:
        ci_ok = check_and_fix_ci(project_dir, branch, provider, mcp_config, settings_file)
        if not ci_ok:
            phase.fail()
except (LLMAuthError, LLMTimeoutError, McpServersUnavailableError) as exc:
    ...  # unchanged (the raise already ended the phase with status=error)
except PushRejectedError as exc:
    ...  # unchanged
```

`ci_wait`, `ci_fix`, `pr_description_refresh`, `issue_resolution`,
`auto_merge`, `label`, `failure_comment`, `formatter_config` come from the
shared helpers.

### fix-conflict (`run_fix_conflict_workflow.body`)

`branch_lookup` exactly as in fix-ci. Then wrap the post-rebase verdict:

```python
with log_phase("merge_verdict") as phase:
    state = _poll_mergeable_state(project_dir, branch)
    ...  # verdict computation unchanged
    if verdict:
        phase.fail()
        _fail(project_dir, verdict, outcome)
        return 1
```

The rest of `body` (branch-moved comment, auto-merge, final label) stays
outside the `with`. `rebase` / `rebase_llm`, `mergeable_wait`,
`issue_resolution`, `auto_merge`, `label`, `failure_comment` come from the
shared helpers.

## ALGORITHM

None beyond the wraps.

## DATA

Exit codes unchanged.

## Tests — write first

Use `phase_lines`; reuse the mocks of the existing fix-ci / fix-conflict tests.

`tests/workflows/fix_ci/test_phase_lines.py`:
1. Branch None → `branch_lookup` `error`, return 1, no `ci_fix_flow`.
2. `check_and_fix_ci` (patched in `fix_ci.core`) → True → `ci_fix_flow` `ok`;
   → False → `error`; raising `LLMTimeoutError` → `error` and the workflow
   still returns 1 via `_fail`.

`tests/workflows/fix_conflict/test_phase_lines.py`:
3. `_poll_mergeable_state` (patched in `fix_conflict.core`) → `"dirty"` →
   `merge_verdict` `error`, return 1.
4. → `"clean"` with an ok rebase outcome → `merge_verdict` `ok`.
5. Branch None → `branch_lookup` `error`.

## Checks

mypy, ruff, pytest `tests/workflows/fix_ci/` and `tests/workflows/fix_conflict/`
(unit filter), `check_file_size`, formatter.
