# Step 2 — Move issue validation to `define_labels_validation.py`, update docs rows

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Step 1 (`define_labels_sync.py`) is already committed. Pure move (issue #1681): follow
> `.claude/knowledge_base/refactoring_principles.md`. Only moves, imports, module boilerplate
> and the five docs references below may change. Finish with all checks green and exactly
> one commit.

Precondition: `src/mcp_coder/cli/commands/define_labels_sync.py` exists and
`define_labels.py` no longer imports `LabelsManager`. If not, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- Create: `src/mcp_coder/cli/commands/define_labels_validation.py`
- Modify: `src/mcp_coder/cli/commands/define_labels.py`
- Rename (`mcp__mcp-workspace__move_file`):
  - `tests/cli/commands/test_define_labels_validate.py` → `tests/cli/commands/test_define_labels_validation.py`
  - `tests/cli/commands/test_define_labels_status.py` → `tests/cli/commands/test_define_labels_validation_status.py`
  - `tests/cli/commands/test_define_labels_staleness.py` → `tests/cli/commands/test_define_labels_validation_staleness.py`
- Modify: `tests/cli/commands/test_define_labels_format.py` (import only)
- Modify: `docs/hub/data-inventory/holds.md`, `jenkins.md`, `status-label.md`

## WHAT (moved unchanged, signatures as today)

```python
class ValidationResults(TypedDict):  # initialized, errors, warnings
def check_status_labels(issue: IssueData, workflow_label_names: set[str]) -> tuple[int, list[str]]
def initialize_issues(issues: list[IssueData], workflow_label_names: set[str],
                      created_label_name: str, issue_manager: IssueManager,
                      dry_run: bool = False) -> list[int]
def calculate_elapsed_minutes(timestamp_str: str) -> int
def check_stale_bot_process(issue: IssueData, label_name: str, timeout_minutes: int | None,
                            issue_manager: IssueManager) -> tuple[bool, int | None]
def validate_issues(issues: list[IssueData], labels_config: dict[str, Any],
                    issue_manager: IssueManager, dry_run: bool = False) -> ValidationResults
```

## HOW

1. **Baseline (tests first):** collect the tests of the three files to be renamed and note the count:
   `run_pytest_check(markers=[<unit filter>], extra_args=["--collect-only", "-q", "tests/cli/commands/test_define_labels_validate.py", "tests/cli/commands/test_define_labels_status.py", "tests/cli/commands/test_define_labels_staleness.py"])`.
2. `mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/cli/commands/define_labels.py", symbol_names=["ValidationResults", "check_status_labels", "initialize_issues", "calculate_elapsed_minutes", "check_stale_bot_process", "validate_issues"], dest_file="src/mcp_coder/cli/commands/define_labels_validation.py")` — dry run first, then apply.
3. Fix up `define_labels_validation.py` — final header:
   ```python
   """Issue initialization and validation for define-labels.

   Assigns the default status label to issues without one, and reports issues
   with multiple status labels or stale bot_busy labels.
   """

   import logging
   from datetime import UTC, datetime
   from typing import Any, TypedDict

   from ...config.label_config import build_label_lookups
   from ...mcp_workspace_github import IssueData, IssueEventType, IssueManager

   logger = logging.getLogger(__name__)
   ```
   Remove the tool's `from mcp_coder.cli.commands.define_labels import logger` and any other
   import back from `define_labels`. Definitions stay byte-identical (keep the
   `# pylint: disable=unused-argument` on `validate_issues`).
4. Fix up `define_labels.py` — final imports:
   ```python
   import argparse
   import json
   import logging

   from ...config.label_config import (
       build_label_lookups,
       get_labels_config_path,
       load_labels_config,
       validate_labels_config,
   )
   from ...mcp_workspace_github import IssueManager
   from ...workflows.utils import resolve_project_dir
   from .define_labels_actions import write_github_actions
   from .define_labels_sync import apply_labels
   from .define_labels_validation import (
       ValidationResults,
       initialize_issues,
       validate_issues,
   )
   ```
   Turn every `define_labels_validation.<name>` call / type hint (in `format_validation_summary`
   and `execute_define_labels`) back into the plain name; remove any module import the tool
   added. Module docstring unchanged.
5. Rename the three test files with `move_file`.
6. In the three renamed files: plain `from mcp_coder.cli.commands.define_labels_validation import …`
   of the symbols they already import; undo any module-qualified rewrite.
7. `test_define_labels_format.py`: import `ValidationResults` from
   `mcp_coder.cli.commands.define_labels_validation`; `format_validation_summary` stays imported
   from `define_labels`.
8. Patches of `define_labels.IssueManager`, `.apply_labels`, etc. stay unchanged
   (`execute_define_labels` still uses those names from `define_labels`).
9. Docs — change path and line number only, line numbers read from the final files:

   | File / row | Old | New target line |
   |---|---|---|
   | `holds.md`, ignore-label `color` | `mc:cli/commands/define_labels.py:642` | `define_labels.py`: `(label["name"], label["color"], label["description"])` inside `ignore_labels = [` in `execute_define_labels` |
   | `jenkins.md`, `stale_timeout_minutes` | `define_labels.py:228` | `define_labels_validation.py`: `name_to_timeout[label["name"]] = label.get("stale_timeout_minutes")` |
   | `status-label.md`, `description` | `mc:cli/commands/define_labels.py:521` | `define_labels_sync.py`: `(label["name"], label["color"], label["description"])` inside `existing_labels = [` in `apply_labels` |
   | `status-label.md`, `category` | `define_labels.py:247` | `define_labels_validation.py`: `category = name_to_category.get(label_name)` |
   | `status-label.md`, `stale_timeout_minutes` | `define_labels.py:228` and shorthand `:150` | `define_labels_validation.py`: the `name_to_timeout[...]` line; `:<n>` = `def check_stale_bot_process(` |

   Keep the `mc:` prefixes as they are. The `define_labels_actions.py:163` row stays untouched.

## ALGORITHM (leftover check)

```
search_files(pattern=r"define_labels_(sync|validation)\.", glob="src/**/*.py")   -> no match
search_files(pattern=r"define_labels_(sync|validation)\.(?!py)", glob="tests/**/*.py") -> only LabelsManager patch strings
search_files(pattern=r"from mcp_coder\.cli\.commands\.define_labels import logger", glob="src/**/*.py")   -> no match
search_files(pattern=r"from mcp_coder\.cli\.commands\.define_labels import logger", glob="tests/**/*.py") -> no match
search_files(pattern=r"define_labels\.py:", glob="docs/hub/**")  -> only the holds.md row
collect-only count of the three renamed files == baseline count
```

## DATA

No data-structure change. `ValidationResults` keeps keys `initialized: list[int]`,
`errors: list[dict[str, Any]]`, `warnings: list[dict[str, Any]]`.

## Checks (all must pass before the commit)

- `mcp__mcp-tools-py__run_format_code`
- `mcp__mcp-tools-py__run_mypy_check`, `run_ruff_check`
- `run_pytest_check` full unit suite (unit filter from `.claude/CLAUDE.md`)
- `run_pylint_check` (required by the issue's acceptance criteria), `run_vulture_check`,
  `run_lint_imports_check`, `run_tach_check`
- `check_file_size(max_lines=650)` reports none of `define_labels.py`, `define_labels_sync.py`,
  `define_labels_validation.py`, `tests/cli/commands/test_define_labels*.py`
- Compact diff against the base branch (`mcp__mcp-workspace__git` diff `<base>...HEAD` after
  committing, or working tree before): only moves, imports, patch strings, module boilerplate,
  the docstring name, the five docs references

Commit (`git_commit` with explicit `paths`, including old and new test file paths and the
three docs files): `refactor(define_labels): move issue validation to define_labels_validation`
