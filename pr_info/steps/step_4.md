# Step 4 — Empty the `cli.commands` and `coordinator` package `__init__`s

## Goal
`cli/commands/__init__.py` eagerly imports commit, coordinator, create_plan, create_pr, help, implement, init,
prompt and verify; `cli/commands/coordinator/__init__.py` imports `commands_vscodeclaude`
(→ `workflows.vscodeclaude`). Importing any single command module therefore loads most of them.

## WHERE
- `src/mcp_coder/cli/commands/__init__.py` → docstring only (`"""CLI command modules."""`)
- `src/mcp_coder/cli/commands/coordinator/__init__.py` → docstring only
- `src/mcp_coder/cli/main.py`: import from the defining modules
  (`.commands.coordinator.commands`, `.commands.coordinator.commands_vscodeclaude`)
- Tests importing from the packages (8 coordinator test files + `test_commands.py`)

## HOW
- Delete the imports and `__all__` from both `__init__.py` files.
- `main.py`:
  `from .commands.coordinator.commands import execute_coordinator_run, execute_coordinator_test` and
  `from .commands.coordinator.commands_vscodeclaude import execute_coordinator_vscodeclaude, execute_coordinator_vscodeclaude_status`.
- Repoint test imports `from mcp_coder.cli.commands.coordinator import execute_coordinator_run` →
  `from mcp_coder.cli.commands.coordinator.commands import execute_coordinator_run`:
  `test_commands_capacity_gate.py`, `test_commands_dispatch_lock.py`, `test_commands_dispatch_order.py`,
  `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_commands_trust_gate.py`,
  `test_integration.py`; `test_commands.py` also imports `execute_coordinator_test` and `format_job_output`.
- Search `src/` and `tests/` for other uses of the package re-exports: imports
  `from mcp_coder.cli.commands import execute_…` / `get_help_text` / `coordinator`, and patch strings
  `mcp_coder.cli.commands.coordinator.execute_…` / `mcp_coder.cli.commands.execute_…`. Repoint each one to
  the defining module. Submodule imports such as `from mcp_coder.cli.commands import verify_sections` keep working.

## Tests
No new tests; the existing suite must pass after the repoints (a patch on a package re-export that no longer
exists fails loudly).

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement step 4 only: reduce
> `src/mcp_coder/cli/commands/__init__.py` and `src/mcp_coder/cli/commands/coordinator/__init__.py` to their
> docstrings and repoint every import and patch string in `src/` and `tests/` that relied on their re-exports.
> No re-exports kept, no behaviour change.
