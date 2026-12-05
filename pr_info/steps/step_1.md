# Step 1 — Move `command_templates`, `workflow_constants`, `core` into `workflows/coordinator`

## LLM prompt

> Read `pr_info/steps/summary.md`, `.claude/knowledge_base/refactoring_principles.md` and this file. Implement step 1 only.
>
> Create the package `mcp_coder.workflows.coordinator`. Move `command_templates.py`, `workflow_constants.py` and `core.py` (in that order) with the `move_module` tool, then move their tests with `move_file`. Drop `DUPLICATE_PROTECTION_SECONDS`. Reduce `cli/commands/coordinator/__init__.py` to the CLI handlers and update the two docs.
>
> No logic changes, no test assertion changes. Run all checks listed in the summary and make one commit.

## WHERE

- New: `src/mcp_coder/workflows/coordinator/__init__.py`, `tests/workflows/coordinator/__init__.py` (empty, like the sibling test packages).
- Moved with `mcp__mcp-tools-py__move_module(source_module, dest_package="src/mcp_coder/workflows/coordinator")`, in this order:
  1. `src/mcp_coder/cli/commands/coordinator/command_templates.py`
  2. `src/mcp_coder/cli/commands/coordinator/workflow_constants.py`
  3. `src/mcp_coder/cli/commands/coordinator/core.py`
- Moved with `mcp__mcp-workspace__move_file` to `tests/workflows/coordinator/`:
  - `test_core_dispatch.py`, `test_core_eligibility.py`
  - `test_command_templates.py`, `test_command_templates_setup.py`, `test_command_templates_windows_cmd.py`
  - any other `test_core_*` / `test_command_templates*` file present (e.g. from #1568)
- Edited:
  - `src/mcp_coder/constants.py`
  - `src/mcp_coder/cli/commands/coordinator/__init__.py`, `commands.py` (imports only, written by rope)
  - the CLI tests importing moved names: `test_commands.py`, `test_commands_capacity_gate.py`, `test_commands_dispatch_order.py`, `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_commands_trust_gate.py`, `test_integration.py`
  - `docs/configuration/config.md`, `docs/architecture/architecture.md`

## WHAT

No new functions. Signatures of the moved symbols are unchanged: `stage_index`, `_filter_eligible_issues`, `get_eligible_issues`, `DispatchResult`, `dispatch_workflow`, `WorkflowConfig`, `WORKFLOW_MAPPING`, all templates and `PRIORITY_ORDER`.

## HOW

1. Create `workflows/coordinator/__init__.py` with only a module docstring, e.g. `"""Coordinator: issue eligibility, workflow dispatch and the dispatch cycle."""`. `move_module` needs the package to exist.
2. Run the three `move_module` calls in order. If a call errors, write one line to `pr_info/.blocked.txt` and stop.
3. `workflow_constants.py` (hand edit, allowed by the issue):
   - Remove `from ....constants import DUPLICATE_PROTECTION_SECONDS` (or rope's rewritten form).
   - Remove the "Re-export … backwards compatibility" comment.
   - Set `__all__ = ["WorkflowConfig", "WORKFLOW_MAPPING"]`.
4. `src/mcp_coder/constants.py`: delete `DUPLICATE_PROTECTION_SECONDS = 50.0` and its two comment lines.
5. `core.py`'s imports of `.command_templates` and `.workflow_constants` stay relative siblings (rope normally keeps or rewrites them; normalise to relative imports, like other `workflows` packages).
6. `src/mcp_coder/workflows/coordinator/__init__.py`: re-export the public names. Moving them here is not a backward-compatibility re-export; it is the new package's API.

   ```python
   from .command_templates import (DEFAULT_TEST_COMMAND, ..., PRIORITY_ORDER, TEST_COMMAND_TEMPLATES, WORKFLOW_TEMPLATES)
   from .core import DispatchResult, dispatch_workflow, get_eligible_issues, stage_index
   from .workflow_constants import WORKFLOW_MAPPING
   __all__ = [...]
   ```

   Templates: exactly the template names that the cli `__init__.py` exports today.
7. `src/mcp_coder/cli/commands/coordinator/__init__.py`: keep only the imports from `.commands` (`execute_coordinator_run`, `execute_coordinator_test`, `format_job_output`) and `.commands_vscodeclaude` (the two vscodeclaude handlers). `__all__` lists these five. Delete every other import, including the ones rope rewrote to point at `workflows.coordinator`.
8. `commands.py`: rope rewrites its imports to `....workflows.coordinator.command_templates` / `.core` / `.workflow_constants`. Keep them; no other change.
9. Tests, imports and patch strings only:
   - In the moved tests: `mcp_coder.cli.commands.coordinator` → `mcp_coder.workflows.coordinator`.
     - Package imports become package imports.
     - `….core` patches become `mcp_coder.workflows.coordinator.core.X`.
     - `_filter_eligible_issues` is not exported by the package: import it from `mcp_coder.workflows.coordinator.core`.
     - The function-local `from mcp_coder.cli.commands.coordinator import command_templates` (`test_command_templates.py` ~line 347) becomes `from mcp_coder.workflows.coordinator import command_templates`.
     - `caplog.set_level(..., logger="mcp_coder.cli.commands.coordinator.core")` → `"mcp_coder.workflows.coordinator.core"`; `logger="mcp_coder.cli.commands.coordinator"` → `"mcp_coder.workflows.coordinator"`.
   - In the CLI tests: `DispatchResult` and `DEFAULT_TEST_COMMAND` now come from `mcp_coder.workflows.coordinator`, and so does `dispatch_workflow` (`test_commands_output_lines.py:13`). `execute_coordinator_*` and `format_job_output` stay imported from `mcp_coder.cli.commands.coordinator`.
   - All `commands.X` patch strings are unchanged in this step: `commands.py` still imports and uses every patched name.
10. Docs:
    - `docs/configuration/config.md` ~line 991: `cli/commands/coordinator/command_templates.py` → `workflows/coordinator/command_templates.py`.
    - `docs/architecture/architecture.md` line 91 (`workflows` row): add `coordinator` to the list.

## ALGORITHM

None (pure move).

## DATA

Unchanged.

## Verify

- Run the checks listed in `summary.md`.
- The test count equals the count before the step. The moved test files keep their names and module-level markers.
- `tests/workflows/coordinator/` needs no conftest: the cli conftest fixtures patch only `commands` / `commands_vscodeclaude` names that the moved tests don't use.
- Search `src` and `tests` for `cli.commands.coordinator.core`, `cli.commands.coordinator.command_templates`, `cli.commands.coordinator.workflow_constants`, `DUPLICATE_PROTECTION_SECONDS` in `.py` files. Expect no matches, except the comment in `src/mcp_coder/jenkins_tools/watch_prs.py` (~line 44): it refers to mcp-workspace's own constant and must not be edited.
- Commit message: `refactor(coordinator): move templates, workflow constants and core to workflows/coordinator`.
