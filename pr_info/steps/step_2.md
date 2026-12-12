# Step 2: split `test_core_workflow.py` → `test_core_safety_net.py`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement only this step: move `TestWorkflowSafetyNet` from
> `tests/workflows/implement/test_core_workflow.py` into the new file
> `tests/workflows/implement/test_core_safety_net.py`, with verbatim copies of
> `_DELIBERATE_HANDLER`, `_NET_HANDLER` and the autouse `_stub_final_check`.
> Update the stale file name in the comment in
> `tests/workflows/implement/test_core_failure_routing.py`. Pure move by hand
> of whole statements — no `move_symbol`, no edits inside the moved code.
> Re-read the files first; line numbers below may have drifted. Run the
> project's checks, then make exactly one commit.

## WHERE

- Source: `tests/workflows/implement/test_core_workflow.py` (706 lines, 16 tests)
- New: `tests/workflows/implement/test_core_safety_net.py`
- Comment fix: `tests/workflows/implement/test_core_failure_routing.py`

## WHAT

Moved: the whole `class TestWorkflowSafetyNet` (≈ lines 508–706, 6 tests:
`test_safety_net_fires_on_unexpected_exception`,
`test_safety_net_does_not_fire_on_normal_success`,
`test_safety_net_does_not_double_handle`,
`test_tracker_prep_error_routes_reason_and_stage`,
`test_caught_exception_triggers_safety_net`,
`test_safety_net_comment_uses_tracker_progress`).

Copied verbatim (they also stay in the original, which uses them):
- the comment block plus `_DELIBERATE_HANDLER` and `_NET_HANDLER` (≈ lines 25–31);
- the autouse fixture `_stub_final_check` (≈ lines 34–48), unchanged —
  including its `run_formatters` patch.

`_make_llm_response` is **not** copied (the safety-net tests don't use it).

New file layout:

```python
"""Tests for the run_guarded safety net around run_implement_workflow."""

import os
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_processing import TaskOutcome
from mcp_coder.workflows.implement.task_tracker_prep import TrackerPrepError

<copied comment + _DELIBERATE_HANDLER + _NET_HANDLER>


<copied @pytest.fixture(autouse=True) def _stub_final_check() -> Iterator[None]>


<moved class TestWorkflowSafetyNet, unchanged>
```

Stays in the original (≈ 505 lines, 10 tests): constants, `_stub_final_check`,
`_make_llm_response`, `TestIntegration`,
`TestRunImplementWorkflowLabelTransitions`, `TestNoPostErrorProgressDisplay`.

## HOW

- Original: remove `import os` (used only by the moved class). Keep
  `TrackerPrepError` (used by `TestIntegration`) and all other imports.
- Original module docstring: drop ", safety net" →
  `"""Tests for implement workflow orchestration (label transitions)."""`
  (docstring split, allowed edit).
- `test_core_failure_routing.py`: in the comment
  `# test_core_sigterm.py and test_core_workflow.py, not here.)` replace
  `test_core_workflow.py` with `test_core_safety_net.py`. Change only the name.
  Leave the module docstring's "Split out of test_core_workflow.py" as is.
- No `pytestmark`; the autouse stubs in `implement/conftest.py` apply as before.

## ALGORITHM

```
count_before = collect-only count of test_core_workflow.py   # expect 16
cut class TestWorkflowSafetyNet
write new file: docstring, imports, copied constants, copied _stub_final_check, pasted class
remove `import os` from original; split original docstring; fix comment name
assert collect counts: original 10, new 6; `_stub_final_check` present in new file
```

If the counts or the block boundaries do not match this description, write one
line to `pr_info/.blocked.txt` and stop.

## DATA

- Collect-only (`--collect-only -q -n 0`): `test_core_workflow.py` 10,
  `test_core_safety_net.py` 6 (before: 16).
- Both files under 650 lines (`check_file_size(max_lines=650)`).

## Commit

`test(implement): split safety-net tests out of test_core_workflow`
