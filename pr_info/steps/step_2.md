# Step 2 — CLI and vscodeclaude: import at module level, patch where names are looked up

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement step 2 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_2.md`.
> Repoint the listed test patch targets first (they fail before the move), then move the
> imports to module level, delete the false "avoid circular import" comments, run all
> checks, and make exactly one commit. Finish with the search in "Final search": no test
> may still target a moved name's old defining-module path. Do not touch the icoder,
> llm or workflow_utils imports; step 3 handles them.

## WHERE / WHAT

Rule for every row: delete the function-local import, add it at module level, and change
each patch target from `<defining module>.<name>` to `<importing module>.<name>`.

| Importing module (new patch prefix) | Name(s) moved | Old patch prefix | Test files to repoint |
|---|---|---|---|
| `mcp_coder.cli.commands.coordinator.commands_vscodeclaude` | `find_untrusted_launch_keys`, `build_eligible_issues_with_branch_check` (from `....workflows.vscodeclaude.issues`), `display_status_table` (from `....workflows.vscodeclaude.status`) | `mcp_coder.workflows.vscodeclaude.issues.` / `.status.` | `tests/cli/commands/coordinator/conftest.py` (autouse fixture — if missed, status tests call real GitHub lookups), `test_vscodeclaude_trust.py`, `test_vscodeclaude_cli.py`, `test_vscodeclaude_rate_limit.py` (targets split over two string lines, e.g. `"...issues."` `"build_eligible_issues_with_branch_check"`), `tests/workflows/vscodeclaude/test_explain.py`, `test_active_set_invariant.py` |
| `mcp_coder.cli.main` | `ensure_truststore` (from `..utils.ssl_setup`) | `mcp_coder.utils.ssl_setup.` | `tests/cli/test_main.py` |
| `mcp_coder.cli.utils` | `__version__` (`from .. import __version__`), `get_current_branch_name` (merge into the existing `from mcp_coder.mcp_workspace_git import ...`) | `mcp_coder.` / `mcp_coder.mcp_workspace_git.` | `tests/cli/test_utils.py` |
| `mcp_coder.cli.commands.create_plan` | `run_create_plan_workflow` | `mcp_coder.workflows.create_plan.` | `tests/cli/commands/test_create_plan.py` |
| `mcp_coder.cli.commands.fix_conflict` | `run_fix_conflict_workflow` | `mcp_coder.workflows.fix_conflict.core.` | `tests/cli/commands/test_fix_conflict.py` (may use its `_CLI` prefix) |
| `mcp_coder.cli.commands.rebase` | `run_rebase_workflow` | `mcp_coder.workflows.rebase.` | `tests/cli/commands/test_rebase.py` |

Leave `cli/main.py`'s `execute_check_branch_status` / `execute_set_status` imports
local — step 4 labels them `startup`.

## Tests first (TDD)

Repoint the patch targets in the files above. Run the affected test files: the new
targets fail with `AttributeError` (the name isn't on the importing module yet). Then
move the imports; the same tests pass.

## HOW

- `cli/main.py`: it has `# ruff: noqa: E402` and calls `faulthandler.enable()` before its
  imports. Put `from ..utils.ssl_setup import ensure_truststore` in the import block
  **below** that call, with the other `..utils` imports.
- Delete the comments that justify the old local imports with a circular import.
  Comments at the moved sites only; leave others.
- Add the imports, then `run_ruff_fix(select=["I"])`, then `run_format_code`.

## ALGORITHM

```
for each row:
    replace old patch prefix with importing-module prefix in listed test files
    delete local import(s) in the importing module (+ their comment)
    add one top-level import (merge with an existing same-module import)
run_ruff_fix(select=["I"]); run_format_code; run checks
run the final search
```

## DATA

None — no return values or data structures change.

## Final search

For each name moved in this step (`find_untrusted_launch_keys`,
`build_eligible_issues_with_branch_check`, `display_status_table`, `ensure_truststore`,
`__version__`, `get_current_branch_name`, `run_create_plan_workflow`,
`run_fix_conflict_workflow`, `run_rebase_workflow`), search `tests/` for the old
defining-module path, covering:
- literal targets (`"mcp_coder.workflows.vscodeclaude.issues.find_untrusted_launch_keys"`),
- targets split over two string lines (`"...issues."` followed by the name),
- prefix-built targets (`f"{PREFIX}.name"` where `PREFIX` is the old module).

Hits that patch the name **in a different importing module** (e.g.
`check_branch_status.get_current_branch_name`, `commit.get_current_branch_name`) are
correct and stay. Any remaining hit on an old defining-module path for a moved name
must be repointed.

## Guards

- If a moved import raises an import-time error (real cycle) in
  `tests/test_module_imports.py` or pytest collection, write one line naming the import
  to `pr_info/.blocked.txt` and stop.
- Repointed lines may wrap; run `check_file_size` (limit 750). If a file exceeds it,
  write one line to `pr_info/.blocked.txt` and stop.

## Checks

`run_format_code`, `run_ruff_check`, `run_pylint_check`, `run_mypy_check`,
`run_pytest_check` (unit markers, `-n auto`; same pass count as the
`Baseline pass count` line in `summary.md`),
`run_lint_imports_check`, `run_tach_check`, `check_file_size`.

## Commit

`refactor(cli): import at module level and patch where names are looked up`
