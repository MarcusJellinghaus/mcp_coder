# Summary — Replace the forked task-tracker parser with mcp-workspace's (#1615)

## Goal

`src/mcp_coder/workflow_utils/task_tracker.py` is a fork of mcp-workspace's
`mcp_workspace/workflows/task_tracker.py`. Upstream (mcp-workspace#460, PR #463)
adopted mcp_coder's parsing rules and public helper names and ported the parser
tests. The fork is pure duplication. This change removes it: the module becomes a
thin re-export shim, and only mcp_coder's own `TASK_TRACKER_TEMPLATE` stays
local.

Follows `.claude/knowledge_base/refactoring_principles.md`, with the extra
allowed edits named in the issue (shim + contract test, vulture whitelist entry,
doc citation).

## Architectural / design changes

- **One door to the upstream parser.** `workflow_utils/task_tracker.py` changes
  from a ~600-line parser into a shim, following the same pattern as
  `checks/file_sizes.py`:
  - explicit `from mcp_workspace.workflows.task_tracker import (...)`;
  - a plain `__all__ = [...]` listing exactly the 14 names in use;
  - no star import, because upstream has no `__all__` and its own
    `TASK_TRACKER_TEMPLATE` would leak in.
- **Template stays local.** mcp_coder's `TASK_TRACKER_TEMPLATE` is the only
  definition left in the module. Upstream's template differs (placeholder step
  tasks, no summary link), and `classify_tracker_content` relies on
  mcp_coder's.
- **Importers are unchanged.** They keep
  `from mcp_coder.workflow_utils.task_tracker import …`, so the `mock.patch`
  targets on consumer modules still work.
- **Classifier uses public upstream helpers.** `task_tracker_classify.py` stays
  in mcp_coder (classification is mcp_coder-only). It imports `is_task_line`,
  `clean_task_name`, `normalize_task_name` and `STEP_HEADER_PATTERN` through the
  shim. The private `_is_task_line`, `_clean_task_name` and
  `_normalize_task_name` are gone; there are no underscore aliases.
- **Import boundary.** The `.importlinter` contract `mcp_workspace_isolation`
  gains one allowed importer, `mcp_coder.workflow_utils.task_tracker -> mcp_workspace`.
  The target is the bare top-level package: import-linter folds external
  subpackages into it. `tach.toml` is not changed, because tach doesn't track
  `mcp_workspace` imports (precedent: `checks/file_sizes.py`).
- **Smaller package surface.** `workflow_utils/__init__.py` no longer
  re-exports task-tracker names. Their only package-level user was
  `tests/test_integration_task_tracker.py`, which is deleted.
- **One intended behaviour difference:** upstream `get_step_progress` assigns
  each task to the nearest preceding `###`+ header by line number. Output is
  identical on trackers without stray checkboxes (before the first step, with an
  empty name, or inside a multi-line HTML comment). The consumers are
  `log_progress_summary` (display) and `round_cap` (implement loop cap).
  Accepted in mcp-workspace#460.
- **Tests:**
  - The parser tests, now duplicated upstream, are deleted. Each test has an
    upstream counterpart in mcp-workspace `tests/workflows/test_task_tracker*.py`.
  - A shim-contract test replaces them. It pins `__all__`, checks that each
    re-exported name is the upstream object, and checks that the template is
    mcp_coder's own.

## Files

### Modified
| File | Change |
|------|--------|
| `src/mcp_coder/workflow_utils/task_tracker.py` | Parser replaced by re-export shim + local `TASK_TRACKER_TEMPLATE` |
| `src/mcp_coder/workflow_utils/task_tracker_classify.py` | Imports + 3 call sites switched to public names |
| `src/mcp_coder/workflow_utils/__init__.py` | Task-tracker import block and `__all__` entries removed |
| `.importlinter` | One `ignore_imports` line in `mcp_workspace_isolation` |
| `vulture_whitelist.py` | Stale `has_incomplete_work` entry removed |
| `docs/hub/data-inventory/issue.md` | Line 37 citation points to the upstream module and public names |
| `tests/workflow_utils/test_task_tracker.py` | Rewritten: parser tests replaced by the shim-contract test |

### Deleted
- `tests/workflow_utils/test_task_tracker_incomplete_tasks.py`
- `tests/workflow_utils/test_task_tracker_parsing.py`
- `tests/workflow_utils/test_task_tracker_scan.py`
- `tests/workflow_utils/test_task_tracker_status.py`
- `tests/workflow_utils/test_task_tracker_step.py`
- `tests/test_integration_task_tracker.py`

### Created
None.

### Kept unchanged
These still import exceptions or the template from the shim:
- `tests/workflow_utils/test_task_tracker_classify.py`, `_restructure_check.py`, `_template.py`, `_validation.py`
- `tests/workflows/implement/test_task_progress_gate.py`
- the other workflow tests that import from the shim

### Out of scope
- the `TaskTrackerStatus` imports in `tests/cli/commands/test_check_branch_status*.py`
- unused files in `tests/workflow_utils/test_data/`
- a version pin on mcp-workspace

## Steps

This is a single step (`step_1.md`). The parts are not independent:
- the deleted tests import private names the shim no longer provides;
- `__init__.py` imports `TaskInfo` / `is_task_done`, which the shim doesn't re-export;
- the classifier's private imports disappear with the parser;
- the vulture entry and the doc citation refer to code this step removes.

Any split would leave a state where the tests can't pass.
