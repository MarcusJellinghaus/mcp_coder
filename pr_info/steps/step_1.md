# Step 1 — Replace the forked parser with a re-export shim

See `pr_info/steps/summary.md` for context, design and the full file list.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_1.md`.
> Implement step 1 exactly as specified. Follow TDD: first write the shim-contract
> test and see it fail, then replace the parser with the shim and see it pass.
> Follow `.claude/knowledge_base/refactoring_principles.md`, with the extra allowed
> edits named in the summary. Do not add fallbacks, local copies or underscore
> aliases. Run all checks listed under **Verify**, then make one commit.

## Preconditions (check first)

1. **Upstream API present.** `mcp_workspace.workflows.task_tracker` must define:
   - `STEP_HEADER_PATTERN`, `TaskTrackerError`, `TaskTrackerFileNotFoundError`,
     `TaskTrackerSectionNotFoundError`
   - `clean_task_name`, `is_task_line`, `normalize_task_name`
   - `get_incomplete_tasks`, `get_incomplete_tasks_and_step`, `get_step_progress`,
     `get_step_states`, `get_task_counts`, `has_incomplete_work`

   Check with `mcp__mcp-tools-py__search_library_files` (scope
   `mcp_workspace.workflows`). If any name is missing, the environment is stale.
   Write one line to `pr_info/.blocked.txt` naming the missing names, and stop.
2. **Upstream test counterparts.** Each test function in the files deleted below
   needs a counterpart in reference project `mcp-workspace`,
   `tests/workflows/` (read it with `mcp__mcp-workspace__search_reference_files` /
   `read_reference_file`). Same class and test name:

   | Deleted file | Upstream counterpart |
   |---|---|
   | `tests/workflow_utils/test_task_tracker.py` (old content) | `test_task_tracker.py` |
   | `tests/workflow_utils/test_task_tracker_incomplete_tasks.py` | `test_task_tracker_incomplete_tasks.py` |
   | `tests/workflow_utils/test_task_tracker_parsing.py` | `test_task_tracker_parsing.py` |
   | `tests/workflow_utils/test_task_tracker_scan.py` | `test_task_tracker_scan.py` |
   | `tests/workflow_utils/test_task_tracker_status.py` | `test_task_tracker_status.py` |
   | `tests/workflow_utils/test_task_tracker_step.py` | `test_task_tracker_step.py` |
   | `tests/test_integration_task_tracker.py` | `test_task_tracker_integration.py` |

   If any test function has no upstream counterpart, write one line to
   `pr_info/.blocked.txt` naming it, and stop.
3. **Test-count baseline.** Before any edit, run
   `mcp__mcp-tools-py__run_pytest_check` with `extra_args=["--collect-only", "-q"]`
   and the same `-m` filter as Verify item 4. Record the total count, the
   count per file being deleted or rewritten, and the count per kept file
   named in the silent-test-loss check under **Verify**.

## WHERE

- `tests/workflow_utils/test_task_tracker.py`: rewrite as the contract test.
- Delete:
  - `tests/workflow_utils/test_task_tracker_incomplete_tasks.py`
  - `tests/workflow_utils/test_task_tracker_parsing.py`
  - `tests/workflow_utils/test_task_tracker_scan.py`
  - `tests/workflow_utils/test_task_tracker_status.py`
  - `tests/workflow_utils/test_task_tracker_step.py`
  - `tests/test_integration_task_tracker.py`
- `src/mcp_coder/workflow_utils/task_tracker.py`: becomes the shim.
- `src/mcp_coder/workflow_utils/task_tracker_classify.py`: public names.
- `src/mcp_coder/workflow_utils/__init__.py`: drop the task-tracker re-exports.
- `.importlinter`: one `ignore_imports` line.
- `vulture_whitelist.py`: drop the stale entry.
- `docs/hub/data-inventory/issue.md`: line 37 citation.

## WHAT

### 1. Test first: `tests/workflow_utils/test_task_tracker.py` (replace whole file)

Use `tests/checks/test_file_sizes.py` as the pattern.

```python
"""Shim-contract tests for mcp_coder.workflow_utils.task_tracker.

The module re-exports mcp_workspace.workflows.task_tracker, the parser that
check_branch_status uses, and keeps mcp-coder's own TASK_TRACKER_TEMPLATE.
These tests assert only the shim contract; parser behaviour is covered by
mcp-workspace's own suite.
"""

import mcp_workspace.workflows.task_tracker as upstream

import mcp_coder.workflow_utils.task_tracker as shim

EXPECTED_NAMES = [
    "STEP_HEADER_PATTERN",
    "TASK_TRACKER_TEMPLATE",
    "TaskTrackerError",
    "TaskTrackerFileNotFoundError",
    "TaskTrackerSectionNotFoundError",
    "clean_task_name",
    "get_incomplete_tasks",
    "get_incomplete_tasks_and_step",
    "get_step_progress",
    "get_step_states",
    "get_task_counts",
    "has_incomplete_work",
    "is_task_line",
    "normalize_task_name",
]


def test_all_is_pinned() -> None:
    """__all__ lists exactly the names mcp-coder uses."""
    assert shim.__all__ == EXPECTED_NAMES


def test_reexports_upstream_objects_and_keeps_own_template() -> None:
    """Parser names are upstream's objects; the template is mcp-coder's own."""
    for name in EXPECTED_NAMES:
        if name != "TASK_TRACKER_TEMPLATE":
            assert getattr(shim, name) is getattr(upstream, name), name
    assert shim.TASK_TRACKER_TEMPLATE != upstream.TASK_TRACKER_TEMPLATE
```

Run it now. It must fail: the module has no `__all__` yet, and its names are
local definitions.

### 2. Delete the duplicated parser tests

Delete the 6 files listed under WHERE with `mcp__mcp-workspace__delete_this_file`.

### 3. Shim: `src/mcp_coder/workflow_utils/task_tracker.py` (replace whole file)

```python
"""Thin shim re-exporting the task-tracker parser from mcp_workspace.

check_branch_status parses trackers with the same upstream module. Only names
mcp-coder uses are re-exported; TASK_TRACKER_TEMPLATE is mcp-coder's own.
"""

from mcp_workspace.workflows.task_tracker import (
    STEP_HEADER_PATTERN,
    TaskTrackerError,
    TaskTrackerFileNotFoundError,
    TaskTrackerSectionNotFoundError,
    clean_task_name,
    get_incomplete_tasks,
    get_incomplete_tasks_and_step,
    get_step_progress,
    get_step_states,
    get_task_counts,
    has_incomplete_work,
    is_task_line,
    normalize_task_name,
)

# mcp-coder's own template, not upstream's: upstream's differs, and
# classify_tracker_content relies on this one classifying as EMPTY.
TASK_TRACKER_TEMPLATE = """..."""  # keep the existing literal byte for byte

__all__ = [
    # the 14 names, same order as EXPECTED_NAMES in the test
]
```

- Copy the existing `TASK_TRACKER_TEMPLATE` string literal unchanged.
- Delete everything else in the file: `logger`, the regexes, `TaskInfo`, all
  private helpers, all function definitions, and the `logging` / `re` /
  `dataclass` / `Path` imports.
- `__all__` must be a plain assignment (`__all__ = [...]`, no annotation),
  because vulture reads only that form.

### 4. Classifier: `src/mcp_coder/workflow_utils/task_tracker_classify.py`

Import block:
```python
from .task_tracker import (
    STEP_HEADER_PATTERN,
    clean_task_name,
    is_task_line,
    normalize_task_name,
)
```
In `_scan_tracker`, rename the call sites only:
- `_is_task_line(line)` → `is_task_line(line)`
- `_normalize_task_name(_clean_task_name(line))` → `normalize_task_name(clean_task_name(line))`

### 5. `src/mcp_coder/workflow_utils/__init__.py`

- Remove the whole `from .task_tracker import (...)` block.
- Remove these `__all__` entries, together with their two group comments
  (`# Task tracker operations`, `# Exception types`):
  - `get_incomplete_tasks`, `get_task_counts`, `has_incomplete_work`, `is_task_done`, `TaskInfo`
  - `TaskTrackerError`, `TaskTrackerFileNotFoundError`, `TaskTrackerSectionNotFoundError`
- Nothing else changes.

### 6. `.importlinter` — contract `mcp_workspace_isolation`

Append to its `ignore_imports`:
```
    mcp_coder.workflow_utils.task_tracker -> mcp_workspace
```
Use the bare top-level package as the target: a deeper target matches nothing,
and lint-imports then fails. Do not change `tach.toml`.

### 7. `vulture_whitelist.py`

Remove these two lines and the blank line after them:
```
# task_tracker.py - Convenience function for simple yes/no checks
_.has_incomplete_work
```

### 8. `docs/hub/data-inventory/issue.md` line 37

Replace:
```
nearest `_is_task_line` / `CHECKBOX_PATTERN` (`mc:workflow_utils/task_tracker.py:16,174`)
```
with:
```
nearest `is_task_line` / `CHECKBOX_PATTERN` (mcp-workspace `src/mcp_workspace/workflows/task_tracker.py:20,185`)
```
- First confirm the line numbers in reference project `mcp-workspace`.
- Leave the doc's dated header (line 3) untouched.

## HOW (integration points)

- All importers keep `from mcp_coder.workflow_utils.task_tracker import …`.
  Patch targets such as
  `mcp_coder.workflows.implement.finalisation.has_incomplete_work` still resolve.
- The classifier reaches upstream helpers only through the shim; it never
  imports `mcp_workspace` itself.

## ALGORITHM

None. The step only re-exports names; it adds no logic.

## DATA

- `shim.__all__: list[str]`: the 14 names, in the order shown.
- Re-exported names are the upstream objects themselves (`is` identity).
- `TASK_TRACKER_TEMPLATE: str`: unchanged mcp-coder template.

## Verify

Run in this order:
1. `mcp__mcp-tools-py__run_format_code`
2. `mcp__mcp-tools-py__run_pylint_check`
3. `mcp__mcp-tools-py__run_mypy_check`
4. `mcp__mcp-tools-py__run_pytest_check` with `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration"]`
5. `mcp__mcp-tools-py__run_lint_imports_check`
6. `mcp__mcp-tools-py__run_tach_check`
7. `mcp__mcp-tools-py__run_vulture_check`
8. `mcp__mcp-tools-py__run_ruff_check`
9. `mcp__mcp-workspace__check_file_size`

Then check that nothing still refers to removed names:
- `mcp__mcp-workspace__search_files` for
  `_is_task_line|_clean_task_name|_normalize_task_name|TaskInfo|is_task_done`
  with glob `**/*.py` → no matches (markdown under `tests/workflow_utils/test_data/`
  may mention `TaskInfo` as tracker text; that is fine).
- The same search for `workflow_utils import` combined with task-tracker names
  → no matches.

Then check that no test was lost silently:
- Collect the tests again (`extra_args=["--collect-only", "-q"]` with the same
  `-m` filter as Verify item 4) and compare with the baseline from
  precondition 3. The count may drop only by the tests in the 7 deleted or
  rewritten files (the 6 deleted files plus the old content of
  `tests/workflow_utils/test_task_tracker.py`), and rise by the 2 new
  contract tests.
- `tests/workflow_utils/test_task_tracker_classify.py`,
  `test_task_tracker_restructure_check.py`, `test_task_tracker_template.py`,
  `test_task_tracker_validation.py` and
  `tests/workflows/implement/test_task_progress_gate.py` must still be
  collected and pass, with the same test count as in the baseline.

Then commit once, passing `paths`.
