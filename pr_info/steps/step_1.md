# Step 1: split `test_task_processing.py` → `test_task_processing_failures.py`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement only this step: move the 11 failure-path tests of
> `TestProcessSingleTask` from `tests/workflows/implement/test_task_processing.py`
> into the new file `tests/workflows/implement/test_task_processing_failures.py`
> as class `TestProcessSingleTaskFailures`. Pure move by hand of whole
> statements — no `move_symbol`, no edits inside the moved code. Re-read the
> file first; line numbers below may have drifted. Run the project's checks,
> then make exactly one commit.

## WHERE

- Source: `tests/workflows/implement/test_task_processing.py` (725 lines, 21 tests)
- New: `tests/workflows/implement/test_task_processing_failures.py`

## WHAT

Moved block — inside `class TestProcessSingleTask`, from
`def test_process_single_task_no_tasks` (≈ line 279, no decorator) through the
end of `test_process_single_task_formatters_fail` (≈ line 511). The block ends
**before** the three `@patch` decorators of
`test_process_single_task_attempt_appends_reminder`, which stays.

The 11 moved tests, in order:
`test_process_single_task_no_tasks`, `test_process_single_task_prompt_error`,
`test_process_single_task_llm_error`, `test_llm_exception_text_becomes_detail`,
`test_empty_llm_response_has_no_detail`, `test_process_single_task_llm_timeout`,
`test_process_single_task_llm_timeout_error`,
`test_process_single_task_mcp_unavailable`, `test_process_single_task_auth`,
`test_process_single_task_no_changes`, `test_process_single_task_formatters_fail`.

New file layout:

```python
"""Tests for process_single_task failure paths."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from mcp_coder.llm.claude_settings import ClaudeSettingsEnvError
from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.task_processing import process_single_task
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE
from tests.workflows.implement.test_task_processing import (
    TRACKER_ALL_DONE,
    _make_llm_response,
    _project,
)


class TestProcessSingleTaskFailures:
    """Test process_single_task failure paths."""

    <moved block, unchanged, including the inline imports of
     LLMTimeoutError and McpServersUnavailableError>
```

Stays in the original (≈ 490 lines, 10 tests): `TRACKER_*` constants,
`_project`, `_make_llm_response`, `_step_name`, the autouse
`_tracker_count_always_decreases`, `TestCommitMessageFile`, the 3 success tests
and the 2 reminder tests of `TestProcessSingleTask`,
`TestProcessSingleTaskGating`, `TestIntegration`.

## HOW

- Remove from the original's imports: `ClaudeSettingsEnvError`, `LLMAuthError`,
  and the `from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE` line.
  Keep every other import (`CheckOutcome` is still used by the success tests).
- Do **not** copy `_tracker_count_always_decreases` into the new file, and do
  not move it to `conftest.py` (see summary). The new file imports only the
  three names above from `test_task_processing`, so that fixture does not
  apply there.
- `TRACKER_ALL_DONE` stays defined in the original (it is now used only by the
  new file's import).
- No `pytestmark`; the autouse stubs in `implement/conftest.py` apply as before.

## ALGORITHM

```
count_before = collect-only count of test_task_processing.py   # expect 21
cut moved block from TestProcessSingleTask
write new file: docstring, imports, class line + docstring, pasted block
remove imports now unused in the original
assert collect counts: original 10, new 11 (sum == count_before)
```

If the counts or the block boundaries do not match this description, write one
line to `pr_info/.blocked.txt` and stop.

## DATA

- Collect-only (`--collect-only -q -n 0`): `test_task_processing.py` 10,
  `test_task_processing_failures.py` 11 (before: 21).
- Both files under 650 lines (`check_file_size(max_lines=650)`).

## Commit

`test(implement): split failure-path tests out of test_task_processing`
