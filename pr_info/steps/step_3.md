# Step 3 — Move `_is_clean` to `git_only.py`

See [summary.md](./summary.md), section "Smaller moves". This is a pure
refactor with no behaviour change. It lets `check_loop.py` (step 4) use
`_is_clean` without importing `engine.py`.

## WHERE

- `src/mcp_coder/workflow_steps/rebase/engine.py` — remove `_is_clean`; import
  it from `.git_only`; drop the now-unused `get_working_tree_status` import.
- `src/mcp_coder/workflow_steps/rebase/git_only.py` — add `_is_clean`
  (unchanged body and docstring) next to `_reset_hard`; import
  `get_working_tree_status` from `mcp_coder.mcp_workspace_git`.
- `tests/rebase_fixtures.py` — patch `get_working_tree_status` on
  `rebase_step_module` (git_only) instead of `rebase_module`.
- `tests/workflow_steps/rebase/test_engine_safety_net.py` — the two
  `_rebase_success_shape` tests patch `get_working_tree_status` on the
  git_only module.

## WHAT

```python
def _is_clean(project_dir: Path) -> bool:  # in git_only.py
```

## HOW

Use `move_symbol` (refactoring tool) or move it by hand. Afterwards, search
`tests/` for `get_working_tree_status` patched on the engine module, and move
every hit to the git_only module.

## DATA

Unchanged: `True` only when the status query succeeded and the tree is clean.

## Tests

No new tests. The existing `_rebase_success_shape` tests (fail-closed status)
cover it after the patch target is moved; all rebase tests must still pass.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement
> step 3 only. Move `_is_clean` from
> `src/mcp_coder/workflow_steps/rebase/engine.py` to `git_only.py` without
> changing its behaviour. Update the imports and the test patch targets
> listed in the step. Run the project's checks; all must pass. Make exactly
> one commit.
