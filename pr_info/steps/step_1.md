# Step 1 — Move label sync to `define_labels_sync.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> Pure move (issue #1681): follow `.claude/knowledge_base/refactoring_principles.md`.
> Only moves, imports, patch targets, module boilerplate and the one docstring name below
> may change. Finish with all checks green and exactly one commit.

## WHERE

- Create: `src/mcp_coder/cli/commands/define_labels_sync.py`
- Modify: `src/mcp_coder/cli/commands/define_labels.py`
- Rename (`mcp__mcp-workspace__move_file`):
  - `tests/cli/commands/test_define_labels_label_changes.py` → `tests/cli/commands/test_define_labels_sync.py`
  - `tests/cli/commands/test_define_labels_ignore.py` → `tests/cli/commands/test_define_labels_sync_ignore.py`
- Modify: `tests/cli/commands/test_define_labels_execute.py`, `tests/cli/commands/test_define_labels.py` (docstring)

## WHAT (moved unchanged, signatures as today)

```python
def _log_dry_run_changes(changes: dict[str, list[str]]) -> None
def calculate_label_changes(existing_labels: list[tuple[str, str, str]],
                            target_labels: list[tuple[str, str, str]]) -> dict[str, list[str]]
def calculate_ignore_label_changes(existing_labels: list[tuple[str, str, str]],
                                   ignore_labels: list[tuple[str, str, str]]) -> dict[str, list[str]]
def apply_labels(project_dir: Path, workflow_labels: list[tuple[str, str, str]],
                 dry_run: bool = False, *,
                 ignore_labels: list[tuple[str, str, str]] | None = None) -> dict[str, list[str]]
```

## HOW

1. **Baseline (tests first):** collect the tests of the two files to be renamed and note the count:
   `run_pytest_check(markers=[<unit filter>], extra_args=["--collect-only", "-q", "tests/cli/commands/test_define_labels_label_changes.py", "tests/cli/commands/test_define_labels_ignore.py"])`,
   then run them normally:
   `run_pytest_check(markers=[<unit filter>], extra_args=["tests/cli/commands/test_define_labels_label_changes.py", "tests/cli/commands/test_define_labels_ignore.py"])`.
   If they do not all pass in that normal run, write one line to `pr_info/.blocked.txt` and stop.
2. `mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/cli/commands/define_labels.py", symbol_names=["_log_dry_run_changes", "calculate_label_changes", "calculate_ignore_label_changes", "apply_labels"], dest_file="src/mcp_coder/cli/commands/define_labels_sync.py")` — dry run first, then apply.
3. Fix up `define_labels_sync.py` — final header:
   ```python
   """Label sync to GitHub for define-labels.

   Calculates and applies workflow label changes; create-only labels (ignore +
   hub labels) are only created when missing, never updated or deleted.
   """

   import logging
   from pathlib import Path

   from ...mcp_workspace_github import LabelsManager

   logger = logging.getLogger(__name__)
   ```
   Remove the tool's `from mcp_coder.cli.commands.define_labels import logger` and any other
   import back from `define_labels`. Function bodies stay byte-identical.
4. Fix up `define_labels.py`:
   - add `from .define_labels_sync import apply_labels`;
   - turn `define_labels_sync.apply_labels(...)` back into `apply_labels(...)` and remove any
     module import (`from . import define_labels_sync` / absolute equivalent) the tool added;
   - remove `LabelsManager` from the `...mcp_workspace_github` import (and `Path` if it became
     unused). Keep everything else; step 2 removes the rest.
5. Rename the two test files with `move_file` (whole-file, git-aware).
6. In `test_define_labels_sync.py` and `test_define_labels_sync_ignore.py`:
   - import `apply_labels`, `calculate_label_changes` / `calculate_ignore_label_changes` from
     `mcp_coder.cli.commands.define_labels_sync` (plain `from … import …`, undo any
     module-qualified rewrite the tool made);
   - patch target `"mcp_coder.cli.commands.define_labels.LabelsManager"` →
     `"mcp_coder.cli.commands.define_labels_sync.LabelsManager"` (3 in `_sync.py`, 4 in `_sync_ignore.py`).
7. `test_define_labels_execute.py`:
   - the 2 `@patch("mcp_coder.cli.commands.define_labels.LabelsManager")` decorators →
     `define_labels_sync.LabelsManager`;
   - in `TestExecuteDefineLabelsHubLabels._run`, replace
     `patch(f"{prefix}.LabelsManager", return_value=mock_manager)` with
     `patch("mcp_coder.cli.commands.define_labels_sync.LabelsManager", return_value=mock_manager)`.
     The other `prefix` patches stay.
8. `test_define_labels.py` module docstring: replace `test_define_labels_label_changes.py`
   with `test_define_labels_sync.py` — that name only.
9. Patches of `define_labels.apply_labels`, `.IssueManager`, `.resolve_project_dir`,
   `.load_labels_config`, `.get_labels_config_path`, `.validate_labels_config`,
   `.write_github_actions` stay unchanged (still plain names in `define_labels`).

## ALGORITHM (leftover check)

```
search_files(pattern=r"define_labels_sync\.", glob="src/**/*.py")    -> no match
search_files(pattern=r"define_labels_sync\.(?!py)", glob="tests/**/*.py")  -> only patch strings
search_files(pattern=r"define_labels\.LabelsManager", glob="src/**/*.py")    -> no match
search_files(pattern=r"define_labels\.LabelsManager", glob="tests/**/*.py")  -> no match
search_files(pattern=r"from mcp_coder\.cli\.commands\.define_labels import logger", glob="src/**/*.py")   -> no match
search_files(pattern=r"from mcp_coder\.cli\.commands\.define_labels import logger", glob="tests/**/*.py") -> no match
collect-only count of the two renamed files == baseline count
```

## DATA

No data-structure change. `apply_labels` still returns the dict with `created`, `updated`,
`deleted`, `unchanged` (+ `ignore_created`, `ignore_unchanged`, `ignore_differs`).

## Checks (all must pass before the commit)

- `mcp__mcp-tools-py__run_format_code`
- `mcp__mcp-tools-py__run_mypy_check`, `run_ruff_check`
- `run_pytest_check` with the unit filter from `.claude/CLAUDE.md` on
  `tests/cli/commands/` `test_define_labels.py`, `_execute.py`, `_format.py`, `_summary.py`,
  `_sync.py`, `_sync_ignore.py`, `_validate.py`, `_status.py`, `_staleness.py`
- Then once, before completing the step: `run_pytest_check` full unit suite (unit filter from
  `.claude/CLAUDE.md`, no path arguments); on failure re-run only the failed tests and the
  files above
- `run_lint_imports_check`, `run_tach_check`, `run_vulture_check`
- `check_file_size(max_lines=650)` reports none of `define_labels.py`, `define_labels_sync.py`,
  `tests/cli/commands/test_define_labels*.py`
- Compact diff (`mcp__mcp-workspace__git` diff): only moves, imports, patch strings, module
  boilerplate, the docstring name

Commit (`git_commit` with explicit `paths`, including both old and new test file paths):
`refactor(define_labels): move label sync to define_labels_sync`
