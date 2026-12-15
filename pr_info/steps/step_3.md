# Step 3 (move, part 2b) — Move the LLM rebase modules into `workflow_steps/rebase/` (pure move)

> **LLM prompt:** Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_3.md`) only. This is a pure move under
> `.claude/knowledge_base/refactoring_principles.md`: only moves, imports, patch
> targets, logger names in tests, test-file renames and stale names in comments /
> docstrings. No logic change. One commit.

## Goal

The eight `workflows/rebase*.py` modules join the package `workflow_steps/rebase/`
created in step 2. Their tests move from `tests/workflows/rebase/` to
`tests/workflow_steps/rebase/`, under names that mirror the new modules; the
orchestrator scaffolding shared with `fix_conflict`'s tests moves to
`tests/rebase_fixtures.py`.

## WHERE — source moves (use `move_file`, i.e. `git mv`)

| From | To |
|---|---|
| `workflows/rebase.py` | `workflow_steps/rebase/engine.py` |
| `workflows/rebase_automated.py` | `workflow_steps/rebase/fallback.py` |
| `workflows/rebase_checks.py` | `workflow_steps/rebase/checks.py` |
| `workflows/rebase_conflicts.py` | `workflow_steps/rebase/conflicts.py` |
| `workflows/rebase_guards.py` | `workflow_steps/rebase/guards.py` |
| `workflows/rebase_permissions.py` | `workflow_steps/rebase/permissions.py` |
| `workflows/rebase_prompt.py` | `workflow_steps/rebase/prompt.py` |
| `workflows/rebase_session.py` | `workflow_steps/rebase/session.py` |

## WHERE — test moves (old → new name)

| From | To |
|---|---|
| `tests/workflows/rebase/conftest.py` | `tests/workflow_steps/rebase/conftest.py` |
| `tests/workflows/rebase/test_rebase_automated.py` | `tests/workflow_steps/rebase/test_fallback.py` |
| `tests/workflows/rebase/test_rebase_permissions.py` | `tests/workflow_steps/rebase/test_permissions.py` |
| `tests/workflows/rebase/test_workflow.py` | `tests/workflow_steps/rebase/test_engine.py` |
| `tests/workflows/rebase/test_workflow_branch_moved.py` | `tests/workflow_steps/rebase/test_engine_branch_moved.py` |
| `tests/workflows/rebase/test_workflow_regression.py` | `tests/workflow_steps/rebase/test_engine_regression.py` |
| `tests/workflows/rebase/test_workflow_safety_net.py` | `tests/workflow_steps/rebase/test_engine_safety_net.py` |
| `tests/workflows/rebase/test_checks.py` | `tests/workflow_steps/rebase/test_checks.py` |
| `tests/workflows/rebase/test_conflicts.py` | `tests/workflow_steps/rebase/test_conflicts.py` |
| `tests/workflows/rebase/test_guards.py` | `tests/workflow_steps/rebase/test_guards.py` |
| `tests/workflows/rebase/test_prompt.py` | `tests/workflow_steps/rebase/test_prompt.py` |
| `tests/workflows/rebase/test_session.py` | `tests/workflow_steps/rebase/test_session.py` |
| `tests/workflows/rebase/test_git_helpers.py` | `tests/workflow_steps/rebase/test_git_helpers.py` |
| `tests/workflows/rebase/test_marker_retry.py` | `tests/workflow_steps/rebase/test_marker_retry.py` |
| `tests/workflows/rebase/test_command_toolkit_binding.py` | `tests/workflow_steps/rebase/test_command_toolkit_binding.py` |
| `tests/workflows/rebase/__init__.py` | deleted (`tests/workflow_steps/rebase/__init__.py` exists since step 2) |
| — | `tests/rebase_fixtures.py` (new, top level like `tests/section_pattern.py`) |

Delete the then empty `tests/workflows/rebase/` folder.

## WHAT — `workflow_steps/rebase/__init__.py`

Add to the step 2 re-exports (and `__all__`):

```python
from .engine import run_rebase_workflow
from .fallback import rebase_with_llm_fallback
from .permissions import rebase_settings_file
```

## HOW — imports

- Inside the package, use relative imports between the moved modules
  (`from .git_only import …`, `from .checks import …`); private names stay private.
  This replaces step 2's temporary `engine` import of `_check_branch_not_moved`,
  `_reset_hard`, `BranchCheck` from `mcp_coder.workflow_steps.rebase.git_only`.
- Production importers outside the package import from `mcp_coder.workflow_steps.rebase`
  (public names only):
  - `cli/commands/rebase.py`: `run_rebase_workflow`, `rebase_settings_file`;
  - `workflows/review/steps.py`: `rebase_with_llm_fallback`;
  - `workflows/fix_conflict/core.py`: `rebase_with_llm_fallback`. If
    `workflows/fix_conflict/steps.py` exists (#1889 landed), swap the rebase imports
    there instead.
- `.importlinter` and `tach.toml` need no change (`workflow_steps` may import
  `llm`, `prompt_manager`, `constants`, `utils`).
- Module docstrings: replace stale names only (e.g. "Lives in ``workflows`` rather
  than…" in `fallback.py` names the old location; reduce it to what is still true,
  "orchestrator in ``rebase.py``" → "``engine.py``").

## Tests — shared fixtures

- **`tests/rebase_fixtures.py`**: move the "run_rebase_workflow orchestrator
  scaffolding" section of the conftest (`_REAL_*`, `_COMPLETED`, `_STOPPED`,
  `_REBASE_ERROR`, `_blob_info`, `_GIT_OK`, `_GIT_FAIL`, `_CLEAN_STATUS`,
  `_FAILED_STATUS`, `_REGRESSION`, `_checked`, the `patched` fixture, `_run`,
  `_start_conflict_loop`) there unchanged, with its imports.
  `tests/workflow_steps/rebase/conftest.py` keeps the git fixtures and conflict-repo
  helpers and imports `patched` from `tests.rebase_fixtures` (`# noqa: F401`) so
  pytest finds it.
- `tests/workflows/fix_conflict/test_output_lines.py` imports from
  `tests.rebase_fixtures` (keeps `test_module_independence`).
- Test imports of scaffolding names: `tests.workflows.rebase.conftest` →
  `tests.rebase_fixtures` or `tests.workflow_steps.rebase.conftest` (wherever the
  name now lives).

## Tests — patch targets (part 2b)

Patch the **defining module**, never a name through the package:

- `mcp_coder.workflows.rebase.<name>` → `mcp_coder.workflow_steps.rebase.engine.<name>`;
- `mcp_coder.workflows.rebase_<x>.<name>` → `mcp_coder.workflow_steps.rebase.<x>.<name>`
  (`rebase_automated` → `fallback`), including module constants such as
  `_REBASE_AUTO` in `tests/workflow_utils/test_phase_lines_shared.py`;
- module objects: `from mcp_coder.workflows import rebase as rebase_module` →
  `from mcp_coder.workflow_steps.rebase import engine as rebase_module`;
  `conflicts_module` → `…rebase import conflicts as conflicts_module`;
  `rebase_checks` → `…rebase import checks as rebase_checks`;
- `tests/cli/commands/test_rebase.py`: `mcp_coder.workflows.rebase_permissions.llm_permissions`
  → `mcp_coder.workflow_steps.rebase.permissions.llm_permissions`; imports of
  `RebaseRunResult` → `…rebase.engine`, `rebase_settings` → `…rebase.permissions`;
- files: the moved tests above, `tests/rebase_fixtures.py`,
  `tests/workflow_utils/test_phase_lines_shared.py`,
  `tests/workflows/{fix_conflict,review}/…` (paths only).
- Patches of a caller's own import (`<caller>.rebase_with_llm_fallback`, …) stay.

## Tests — caplog (part 2b, 17 sites)

- `"mcp_coder.workflows.rebase"` → `"mcp_coder.workflow_steps.rebase.engine"`:
  `test_git_helpers.py` (1), `test_engine.py` (9), `test_engine_safety_net.py` (4).
- `"mcp_coder.workflows.rebase_session"` → `"mcp_coder.workflow_steps.rebase.session"`:
  `test_session.py` (3).
- `"mcp_coder.workflow_steps.rebase"` stays valid (parent logger captures child
  records). Filters written as `r.name == <module>.__name__` follow the module object.

## Other files

- `vulture_whitelist.py`: comments naming moved test paths
  (`workflows/rebase/test_command_toolkit_binding.py` →
  `workflow_steps/rebase/test_command_toolkit_binding.py`,
  `workflows/rebase/test_prompt.py` → `workflow_steps/rebase/test_prompt.py`,
  `tests/workflows/rebase/test_rebase_permissions.py` →
  `tests/workflow_steps/rebase/test_permissions.py`).
- `docs/architecture/toolkit-interface.md`: module paths (`workflows/rebase*.py` →
  `workflow_steps/rebase/*.py`).

## Verify (refactoring principles)

- Collected test count of the moved rebase tests (plus the fix_conflict and
  phase-line tests that use them) equals the count before the move. If it differs,
  write one line to `pr_info/.blocked.txt` and stop.
- No `mcp_coder.workflows.rebase` string or import and no `tests.workflows.rebase`
  import remains in `src/`, `tests/`, `docs/`, `vulture_whitelist.py`.
- Compact diff shows only renames, imports, patch targets, logger names, comments.

## DATA

No data changes.
