# Step 3 — Split `tests/workflows/vscodeclaude/test_assessment_layers.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`).
> This is a pure move of whole top-level blocks by hand. Copy every moved block verbatim and in original relative order, changing nothing inside it.
> Allowed edits: import lines and the module docstrings given below.
> Produce exactly one commit.

## Precondition

Re-read `tests/workflows/vscodeclaude/test_assessment_layers.py` and collect it (`--collect-only -q`).
If it does not collect exactly 101 tests, or the blocks named below are missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `tests/workflows/vscodeclaude/test_assessment_layers_decide.py`
- Modify `tests/workflows/vscodeclaude/test_assessment_layers.py`

Builders stay in `tests/workflows/vscodeclaude/conftest.py`, unchanged.

## WHAT (blocks to move; line numbers as of planning, re-check)

To `test_assessment_layers_decide.py`, in this order:
1. `_NO_WINDOW = make_inactive(LivenessRule.NO_WINDOW)`, `_LONG`, `_SHORT` (~L256–258). They must stay above `TestDecideGuards`, whose `parametrize` reads them at import time.
2. `class TestDecideGuards`, `class TestDecide`, `class TestDestructiveInvariant` (~L261–520)
3. `_closed_session(*, git_status="Clean", no_window=False, eligible=False, unknown=False) -> SessionAssessment` and `class TestWouldDelete` (~L593–640). These sit after `TestAssessSession` in the original, and `TestAssessSession` stays.

Stays in `test_assessment_layers.py`: `TestAssessLiveness`, `TestAssessIssueState`, `TestAssessTransition`, `TestAssessSession`, `TestSerializer`.

## HOW (imports)

`test_assessment_layers_decide.py` (`make_inactive` comes from the conftest because `_NO_WINDOW` calls it at import time):
```python
from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    CONFIRMING_REASON,
    INACTIVE_CONFIRM_SECONDS,
    NO_WINDOW_REASON,
    assess_issue_state,
    assess_session,
    decide,
    guard_reason,
    would_delete,
)
from mcp_coder.workflows.vscodeclaude.types import (
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
)
from tests.workflows.vscodeclaude.conftest import (
    NO_FLIP,
    make_active,
    make_eligible_state,
    make_inactive,
    make_issue_facts,
    make_signals,
    make_stale_state,
    make_transition,
)
```

`test_assessment_layers.py`: drop `CONFIRMING_REASON`, `NO_WINDOW_REASON`, `decide`, `guard_reason`, `would_delete`, `NO_FLIP`, `make_eligible_state` and `make_stale_state`. Keep `replace` (`TestSerializer`), `Any` (`TestAssessSession`), `INACTIVE_CONFIRM_SECONDS` (`TestAssessTransition`), `SessionAssessment` (`TestAssessSession`) and all other imports.

## Docstrings

`test_assessment_layers.py`: keep the docstring and remove only its last sentence ("The decide layer owns … can be produced.").

`test_assessment_layers_decide.py`:
```
"""Tests for the pure decide layer (``decide``, ``guard_reason``, ``would_delete``).

The decide layer owns the full git-status safety matrix and is the ONLY place
a destructive DELETE can be produced.
"""
```

## ALGORITHM

```
read test_assessment_layers.py; record collect-only count (101)
write test_assessment_layers_decide.py = docstring + imports + block 1-2 + block 3 (verbatim)
delete both blocks from test_assessment_layers.py; trim its imports and docstring
verify counts 48 + 53 == 101, sizes < 650, checks green; commit
```

## DATA / verification

- Collect-only: `test_assessment_layers.py` 48, `test_assessment_layers_decide.py` 53 (sum 101).
- `check_file_size(max_lines=650)` reports neither file.
- The compact diff against the base branch for the whole branch shows only moves, imports and the allowed docstring edits.
- Run the project's checks for the changed test files.

Commit message: `test(vscodeclaude): split test_assessment_layers into a decide file`
