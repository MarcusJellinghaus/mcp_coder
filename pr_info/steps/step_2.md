# Step 2 — Move all rebase code into `workflow_steps/rebase/` (pure move)

> **LLM prompt:** Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_2.md`) only. This is a pure move under
> `.claude/knowledge_base/refactoring_principles.md`: only moves, imports, patch
> targets, logger names in tests, and stale names in comments / docstrings. No
> logic change. One commit.

## Goal

The package `workflow_steps/rebase/` replaces `workflow_steps/rebase.py` and the
eight `workflows/rebase*.py` modules. Tests move to `tests/workflow_steps/rebase/`.

## WHERE — source moves (use `move_file`, i.e. `git mv`)

| From | To |
|---|---|
| `workflow_steps/rebase.py` | `workflow_steps/rebase/git_only.py` |
| `workflows/rebase.py` | `workflow_steps/rebase/engine.py` |
| `workflows/rebase_automated.py` | `workflow_steps/rebase/fallback.py` |
| `workflows/rebase_checks.py` | `workflow_steps/rebase/checks.py` |
| `workflows/rebase_conflicts.py` | `workflow_steps/rebase/conflicts.py` |
| `workflows/rebase_guards.py` | `workflow_steps/rebase/guards.py` |
| `workflows/rebase_permissions.py` | `workflow_steps/rebase/permissions.py` |
| `workflows/rebase_prompt.py` | `workflow_steps/rebase/prompt.py` |
| `workflows/rebase_session.py` | `workflow_steps/rebase/session.py` |

Move `workflow_steps/rebase.py` first, then create the package `__init__.py`.

## WHAT — `workflow_steps/rebase/__init__.py`

Docstring + re-exports only, with `__all__`:

```python
from .engine import run_rebase_workflow
from .fallback import rebase_with_llm_fallback
from .git_only import (
    BRANCH_MOVED_NEXT_STEP, BRANCH_MOVED_REASON, PLAIN_REASONS, WARN_REASONS,
    LlmRebaseStats, RebaseOutcome, RebaseReason,
    attempt_rebase_and_push, comment_reason, plain_reason, poll_mergeable_state,
    rebase_and_push_or_reset, rebase_outcome_line,
)
from .permissions import rebase_settings_file
```

## HOW — imports

- Inside the package, use relative imports between the moved modules
  (`from .git_only import …`, `from .checks import …`); private names stay private.
- Production importers outside the package import from `mcp_coder.workflow_steps.rebase`
  (public names only):
  - `cli/commands/rebase.py`: `run_rebase_workflow`, `rebase_settings_file`;
  - `workflows/review/steps.py`: `rebase_with_llm_fallback`;
  - `workflows/fix_conflict/core.py`: `rebase_with_llm_fallback`. If
    `workflows/fix_conflict/steps.py` exists (#1889 landed), swap the rebase imports
    there instead.
  - Existing `from mcp_coder.workflow_steps.rebase import <public>` lines stay as they are.
- `.importlinter` and `tach.toml` need no change (`workflow_steps` may import
  `llm`, `prompt_manager`, `constants`, `utils`).
- Module docstrings: replace stale names only (e.g. "Lives in ``workflows`` rather
  than…" in `fallback.py` names the old location; reduce it to what is still true,
  "orchestrator in ``rebase.py``" → "``engine.py``").

## Tests — moves

| From | To |
|---|---|
| `tests/workflow_steps/test_rebase*.py` (7 files) | `tests/workflow_steps/rebase/` (same file names) |
| `tests/workflow_steps/test_rebase_or_reset.py` (step 1) | `tests/workflow_steps/rebase/` |
| `tests/workflows/rebase/*.py` (incl. `__init__.py`, `conftest.py`) | `tests/workflow_steps/rebase/` (same file names) |

`tests/workflow_steps/test_phase_lines_rebase_merge.py` stays. Delete the empty
`tests/workflows/rebase/` folder.

- **`tests/rebase_fixtures.py`** (new, top level like `tests/section_pattern.py`):
  move the "run_rebase_workflow orchestrator scaffolding" section of the conftest
  (`_REAL_*`, `_COMPLETED`, `_STOPPED`, `_REBASE_ERROR`, `_blob_info`, `_GIT_OK`,
  `_GIT_FAIL`, `_CLEAN_STATUS`, `_FAILED_STATUS`, `_REGRESSION`, `_checked`, the
  `patched` fixture, `_run`, `_start_conflict_loop`) there unchanged.
  `tests/workflow_steps/rebase/conftest.py` keeps the git fixtures and conflict-repo
  helpers and imports `patched` from `tests.rebase_fixtures` (`# noqa: F401`) so
  pytest finds it.
- `tests/workflows/fix_conflict/test_output_lines.py` imports from
  `tests.rebase_fixtures` (keeps `test_module_independence`).
- Test imports of scaffolding names: `tests.workflows.rebase.conftest` →
  `tests.rebase_fixtures` or `tests.workflow_steps.rebase.conftest` (wherever the
  name now lives).

## Tests — patch targets and logger names

- Patch the **defining module**, never a name through the package:
  - `mcp_coder.workflow_steps.rebase.<private or shim name>` → `…rebase.git_only.<name>`
    (module constants `_MODULE` / `_STEP` / `_REBASE` / `_REBASE_MODULE`);
  - `mcp_coder.workflows.rebase.<name>` → `…workflow_steps.rebase.engine.<name>`;
  - `mcp_coder.workflows.rebase_<x>.<name>` → `…workflow_steps.rebase.<x>.<name>`
    (`rebase_automated` → `fallback`);
  - module objects: `from mcp_coder.workflows import rebase as rebase_module` →
    `from mcp_coder.workflow_steps.rebase import engine as rebase_module`;
    `rebase_step_module` → `git_only`; `conflicts_module` → `conflicts`.
- Patches of a caller's own import (`<caller>.rebase_with_llm_fallback`,
  `<caller>.poll_mergeable_state`, …) stay.
- `caplog` logger names (17 sites): `"mcp_coder.workflows.rebase"` →
  `"mcp_coder.workflow_steps.rebase.engine"`, `"mcp_coder.workflows.rebase_session"`
  → `"…rebase.session"`, `"mcp_coder.workflow_steps.rebase"` stays valid (parent
  logger captures child records).
- Other test files naming moved modules (`tests/utils/test_toolkit_config.py`,
  `tests/cli/commands/test_verify_toolkit_rows.py`, `tests/cli/commands/test_rebase.py`,
  `tests/workflow_utils/test_phase_lines_shared.py`, `tests/workflows/{create_pr,implement,review,fix_conflict}/…`): update paths only.

## Other files

- `vulture_whitelist.py`: comments naming moved test paths.
- `docs/architecture/toolkit-interface.md`: module paths (`workflows/rebase*.py` →
  `workflow_steps/rebase/*.py`).

## Verify (refactoring principles)

- Collected test count of the moved rebase tests equals the count before the move.
  If it differs, write one line to `pr_info/.blocked.txt` and stop.
- No `mcp_coder.workflows.rebase` string or import remains in `src/`, `tests/`,
  `docs/`, `vulture_whitelist.py`.
- Compact diff shows only renames, imports, patch targets, logger names, comments.

## DATA

No data changes.
