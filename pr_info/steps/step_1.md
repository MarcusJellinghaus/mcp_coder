# Step 1 — Move `WORKFLOW_MAPPING` and its lookups to `config/workflow_mapping.py`

## LLM prompt

Read `pr_info/steps/summary.md` (design change 1) and this file. Implement step 1 only: create
`mcp_coder/config/workflow_mapping.py`, move `WorkflowConfig`, `WORKFLOW_MAPPING` and the lookups
`STEP_OF_LABEL`, `DISPATCH_OF_STEP`, `BUSY_OF_STEP` there, update every importer, delete
`workflows/coordinator/workflow_constants.py`. Tests first (move the lookup test), then the move. Pure
move: no behaviour change. Run format, pylint, mypy, pytest (fast unit set), tach, lint-imports,
vulture; commit once.

## WHERE

- Create `src/mcp_coder/config/workflow_mapping.py`
- Create `tests/config/test_workflow_mapping.py`
- Delete `src/mcp_coder/workflows/coordinator/workflow_constants.py` (use `move_file` to the new path
  first to keep history, then edit — or `move_symbol`; either is fine)
- Update importers:
  - `src/mcp_coder/hub/core/assess/jenkins_mismatch.py` — drop the three lookup definitions, import
    `BUSY_OF_STEP`, `DISPATCH_OF_STEP`, `STEP_OF_LABEL` from `mcp_coder.config.workflow_mapping`
  - `src/mcp_coder/hub/core/cycles/launch_bot.py`
  - `src/mcp_coder/workflows/coordinator/__init__.py` — remove the `WORKFLOW_MAPPING` import and its
    `__all__` entry (no re-export)
  - `src/mcp_coder/workflows/coordinator/core.py`, `cycle.py` (`from .workflow_constants import …`
    → `from mcp_coder.config.workflow_mapping import WORKFLOW_MAPPING`)
  - `tests/workflows/coordinator/test_core_dispatch.py`, `tests/workflows/coordinator/test_command_templates.py`
    (import `WORKFLOW_MAPPING` from `mcp_coder.config.workflow_mapping`; keep the other names from
    where they come today)
  - `tests/hub/core/assess/test_jenkins_mismatch.py` — remove the lookup imports and
    `test_step_tables_from_workflow_mapping` (moved to the new test file)
  - `vulture_whitelist.py` — comment `# workflow_constants.py - WorkflowConfig TypedDict fields`
    → `# config/workflow_mapping.py - WorkflowConfig TypedDict fields`
- Search afterwards for `workflow_constants` in `src/` and `tests/`: no hits may remain
  (`docs/` is step 7; `docs/architecture/dependencies/pydeps_graph.dot` is generated — leave it).

## WHAT

```python
# src/mcp_coder/config/workflow_mapping.py
"""Bot workflow per status label (pure data) and its derived lookups. ..."""
from typing import TypedDict

class WorkflowConfig(TypedDict):  # unchanged: workflow, branch_strategy, next_label
    ...

WORKFLOW_MAPPING: dict[str, WorkflowConfig] = {...}   # unchanged content
STEP_OF_LABEL: dict[str, str]      # dispatch label and busy label -> workflow step
DISPATCH_OF_STEP: dict[str, str]   # workflow step -> dispatch label
BUSY_OF_STEP: dict[str, str]       # workflow step -> busy label (next_label)
__all__ = ["WorkflowConfig", "WORKFLOW_MAPPING", "STEP_OF_LABEL", "DISPATCH_OF_STEP", "BUSY_OF_STEP"]
```

Copy the lookup comprehensions and their docstrings verbatim from `jenkins_mismatch.py`. Module
docstring: merge the old `workflow_constants.py` docstring (label names must match `labels.json`,
keyed by name) with one line on the lookups.

## HOW

- `config` is the foundation layer and must have no internal dependencies: the new module imports
  only `typing`.
- `jenkins_mismatch.py` keeps using the lookups unchanged (`_step_build`, `mismatch_facts`).

## Tests (write first)

`tests/config/test_workflow_mapping.py`:
- the moved `test_step_tables_from_workflow_mapping` (plan-ready / implementing ↔ implement,
  code-review not in `STEP_OF_LABEL`), using label-name constants or literals;
- every `WORKFLOW_MAPPING` key and `next_label` maps to its `workflow` in `STEP_OF_LABEL`;
  `DISPATCH_OF_STEP` / `BUSY_OF_STEP` invert it.

## DATA

No new data; same dict contents as before.
