# Step 1 — Split `create_plan/core.py` into `constants.py`, `prompts.py` and `core.py`

Read `pr_info/steps/summary.md` first. This is a **pure move**: follow
`.claude/knowledge_base/refactoring_principles.md`. Logic, statements and comments inside the moved
code do not change.

## LLM prompt

> Implement Step 1 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_1.md`.
> Move `FAILURE_LABELS` and `PLAN_CREATION_LABEL` from `src/mcp_coder/workflows/create_plan/core.py`
> into a new `constants.py`. Then move the prompt chain (`PROMPT_3_TIMEOUT`, `_load_prompt_or_exit`,
> `format_initial_prompt`, `_prompt_failure`, `run_planning_prompts`) into a new `prompts.py`, using
> `mcp__mcp-tools-py__move_symbol` (dry run first) in exactly that order. Fix up the imports, update the
> package `__init__.py` and the test patch targets listed in this step, and change only the texts this
> step names. Change no logic. Run format, mypy, ruff and the listed tests, then make one commit.

## Precondition

Run `mcp__mcp-tools-py__list_symbols("src/mcp_coder/workflows/create_plan/core.py")`. It must list
`FAILURE_LABELS`, `PLAN_CREATION_LABEL`, `PROMPT_3_TIMEOUT`, `_load_prompt_or_exit`,
`format_initial_prompt`, `_prompt_failure` and `run_planning_prompts`. If any one is missing, write one
line to `pr_info/.blocked.txt` naming the missing symbol, and stop.

## WHERE

Source:
- `src/mcp_coder/workflows/create_plan/constants.py` — new
- `src/mcp_coder/workflows/create_plan/prompts.py` — new
- `src/mcp_coder/workflows/create_plan/core.py` — shrinks
- `src/mcp_coder/workflows/create_plan/__init__.py` — import source changes

Tests (only the edits the move requires):
- `tests/workflows/create_plan/test_prompt_execution.py` — patch-target constant (renamed in step 2)
- `tests/workflows/create_plan/test_plan_prompt_slots.py` — patch-target constant
- `tests/workflows/create_plan/test_output_lines.py` — 3 patch targets
- `tests/workflows/create_plan/test_prompt_failure_auth.py` — import (done by `move_symbol`; verify it)
- `tests/workflows/review/test_prototype_session_interleave.py` — text only

## WHAT

No new functions. The signatures that move are unchanged:

```python
# create_plan/constants.py
FAILURE_LABELS: dict[str, str]          # reason -> label ID
PLAN_CREATION_LABEL = "Plan creation"

# create_plan/prompts.py
PROMPT_3_TIMEOUT = 600
def _load_prompt_or_exit(header: str) -> str: ...
def format_initial_prompt(prompt_template: str, issue_data: IssueData) -> str: ...
def _prompt_failure(prompt_number: int, exc: Exception) -> WorkflowFailure: ...
def run_planning_prompts(
    project_dir: Path, issue_data: IssueData, provider: str,
    mcp_config: str | None = None, settings_file: str | None = None,
) -> tuple[bool, WorkflowFailure | None]: ...

# create_plan/core.py keeps
logger
def _handle_workflow_failure(failure, project_dir, update_issue_labels, post_issue_comments, issue_number) -> None: ...
def run_create_plan_workflow(issue_number, project_dir, provider, mcp_config=None, settings_file=None,
                             update_issue_labels=False, post_issue_comments=False) -> int: ...
```

## HOW — tool calls, in this order

The order matters. If the constants stayed in `core.py`, `prompts.py` would import them from `core`,
and `core` imports `prompts`: an import cycle.

1. `move_symbol(source_file="src/mcp_coder/workflows/create_plan/core.py",
   symbol_names=["FAILURE_LABELS", "PLAN_CREATION_LABEL"],
   dest_file="src/mcp_coder/workflows/create_plan/constants.py", dry_run=True)`. Review the dry run,
   then run it with `dry_run=False`.
2. `move_symbol(source_file="src/mcp_coder/workflows/create_plan/core.py",
   symbol_names=["PROMPT_3_TIMEOUT", "_load_prompt_or_exit", "format_initial_prompt", "_prompt_failure", "run_planning_prompts"],
   dest_file="src/mcp_coder/workflows/create_plan/prompts.py", dry_run=True)`. Review the dry run,
   then run it with `dry_run=False`.

Fallback (epic #1629): if the dry-run output needs more fix-up than the moved code itself, move the
whole top-level statements by hand instead (`refactoring_principles.md`, "How to move"). The end result
below is the same either way.

### Fix-ups after the tool calls (known `move_symbol` behaviour)

- Turn module-qualified uses (`constants.FAILURE_LABELS`, `prompts.run_planning_prompts`, ...) back
  into plain names imported with `from .constants import ...` / `from .prompts import ...`.
- Use relative imports inside the package (`.constants`, `.prompts`).
- `prompts.py` must import nothing from `.core`, `logger` included. It defines its own logger.
- The comments directly above `FAILURE_LABELS`, `PLAN_CREATION_LABEL` and `PROMPT_3_TIMEOUT` move with
  them, unchanged. The `# Setup logger` comment stays in `core.py` above `logger`.
- Add a one-line module docstring to each new file:
  - `constants.py`: `"""Constants shared by the create_plan workflow modules."""`
  - `prompts.py`: `"""LLM prompt chain of the create_plan workflow and classification of its failures."""`

### Target import blocks

`prompts.py` (after the docstring):

```python
import logging
import sys
from pathlib import Path

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import prompt_llm
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.llm.storage.session_storage import store_session
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.prompt_slots import fill_prompt, resolve_prompt_slots
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    format_mcp_unavailable_message,
    llm_failure_reason,
)

from .constants import FAILURE_LABELS, PLAN_CREATION_LABEL

logger = logging.getLogger(__name__)
```

`core.py`:
- Removes the imports that only the prompt code used: `sys`, `PROMPTS_FILE_PATH`,
  `prepare_llm_environment`, `prompt_llm`, `McpServersUnavailableError`, `store_session`, `IssueData`,
  `get_prompt`, `get_branch_name_for_logging`, `fill_prompt`, `resolve_prompt_slots`,
  `format_mcp_unavailable_message`, `llm_failure_reason`. ruff F401 flags any that are left.
- Keeps `logging`, `time`, `replace`, `Path`, `DEFAULT_IGNORED_BUILD_ARTIFACTS`, the
  `mcp_workspace_git` imports, `OUTPUT`, `check_formatter_config`, `format_best_effort`,
  `WorkflowFailure`, `build_failure_comment`, `format_elapsed_time`, `get_diff_stat`,
  `handle_workflow_failure`, `run_guarded`, `log_phase` and the `.prerequisites` imports.
- Adds:

  ```python
  from .constants import FAILURE_LABELS, PLAN_CREATION_LABEL
  from .prompts import run_planning_prompts
  ```

- Module docstring: drop "LLM prompt execution". The result reads:

  ```python
  """Core orchestration for the create_plan workflow.

  Contains the main workflow orchestrator and helper functions.
  """
  ```

`__init__.py`: import `_handle_workflow_failure` and `run_create_plan_workflow` from `.core`, and
`_load_prompt_or_exit`, `format_initial_prompt` and `run_planning_prompts` from `.prompts`. `__all__`
is unchanged.

### Test edits

- `test_prompt_execution.py`: rename `_CORE` → `_PROMPTS_MODULE` everywhere (`edit_file` with
  `replace_all=True`). Set its value to `"mcp_coder.workflows.create_plan.prompts"`. Every target in
  this file (`get_prompt`, `prompt_llm`, `store_session`) moves.
- `test_plan_prompt_slots.py`: the same rename and value change. Its `get_prompt`,
  `resolve_prompt_slots`, `prompt_llm` and `store_session` targets all move. The existing `_PROMPTS`
  dict is a different name; leave it alone.
- `test_output_lines.py`: add `_PROMPTS_MODULE = "mcp_coder.workflows.create_plan.prompts"` on the line
  after `_CORE`. Change only the `get_prompt`, `store_session` and `prompt_llm` targets to
  `f"{_PROMPTS_MODULE}...."`. Every other `_CORE` target stays, `_CORE.time` included.
- `test_prompt_failure_auth.py`: check that its import now reads
  `from mcp_coder.workflows.create_plan.prompts import _prompt_failure`.
- `test_prototype_session_interleave.py`: replace `core.py` with `prompts.py` where it names the
  create_plan resume sites. These are the 4 places: two in the module docstring (`` ``core.py`` style ``
  and `` (``create_plan`` / ``core.py``) ``), one in the docstring of
  `test_reuse_original_id_vs_recapture_returned_id`, and one in the `logger.warning` text
  `"create_plan/core.py reuse-original resume sites ..."`. No other edits in this file.

## ALGORITHM

None. This is a pure move. Execution order: move the constants → move the prompts → fix up the
imports, logger and docstrings → update `__init__` → update the patch targets → change the texts.

## DATA

No data-structure or return-value changes. `FAILURE_LABELS` keeps its keys and values;
`run_planning_prompts` still returns `(bool, WorkflowFailure | None)`.

## Checks (all must pass before the commit)

1. `mcp__mcp-tools-py__run_format_code`
2. `mcp__mcp-tools-py__run_mypy_check`
3. `mcp__mcp-tools-py__run_ruff_check` (no F401 left in `core.py`)
4. `mcp__mcp-tools-py__run_lint_imports_check` and `mcp__mcp-tools-py__run_tach_check`
5. Run pytest on `tests/workflows/create_plan/` with the unit marker filter from `CLAUDE.md`:
   `extra_args=["tests/workflows/create_plan"]`.
6. No silent mock: `search_files(pattern="_CORE}\\.(get_prompt|prompt_llm|store_session|resolve_prompt_slots)", glob="tests/workflows/create_plan/*.py")`
   must return 0 matches.
7. `search_files(pattern="from \\.core|create_plan\\.core", glob="src/mcp_coder/workflows/create_plan/prompts.py")`
   must return 0 matches.

## Commit

One commit, for example:
`refactor(create_plan): split prompt chain and constants out of core.py`
