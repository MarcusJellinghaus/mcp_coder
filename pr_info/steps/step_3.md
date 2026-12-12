# Step 3: split `test_finalisation.py` → `test_finalisation_commit_message.py`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
> Implement only this step: move the 4 commit-message-source tests of
> `TestRunFinalisation` from `tests/workflows/implement/test_finalisation.py`
> into the new file `tests/workflows/implement/test_finalisation_commit_message.py`
> as class `TestRunFinalisationCommitMessage`, with a verbatim copy of that
> file's `_make_llm_response`. Pure move by hand of whole statements — no
> `move_symbol`, no edits inside the moved code. Re-read the file first; line
> numbers below may have drifted. Run the project's checks, then make exactly
> one commit.

## WHERE

- Source: `tests/workflows/implement/test_finalisation.py` (655 lines, 19 tests)
- New: `tests/workflows/implement/test_finalisation_commit_message.py`

## WHAT

Moved block — inside `class TestRunFinalisation`, from the first `@patch`
decorator of `test_run_finalisation_strips_trailers_from_file` (≈ line 123)
through the end of `test_run_finalisation_uses_default_message_when_llm_fails`
(≈ line 306). The block ends **before** the decorators of
`test_run_finalisation_no_commit_when_no_changes`, which stays.

The 4 moved tests, in order:
`test_run_finalisation_strips_trailers_from_file`,
`test_run_finalisation_all_trailer_file_falls_back_to_llm`,
`test_run_finalisation_uses_llm_generated_message_when_file_missing`,
`test_run_finalisation_uses_default_message_when_llm_fails`.

Copied verbatim: the `# Reusable LLMResponseDict mock value` comment and
`_make_llm_response` from `test_finalisation.py` (≈ lines 12–21). Do **not**
import the `test_task_processing` helper of the same name — its default text
and return type differ.

New file layout:

```python
"""Tests for the commit message source used by run_finalisation."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from mcp_coder.workflows.implement.finalisation import run_finalisation


# Reusable LLMResponseDict mock value
def _make_llm_response(text: str = "LLM response text") -> dict[str, Any]:
    ...  # verbatim copy


class TestRunFinalisationCommitMessage:
    """Tests for the commit message run_finalisation commits with."""

    <moved block, unchanged>
```

Stays in the original (≈ 470 lines, 15 tests): `_make_llm_response`, the other
9 tests of `TestRunFinalisation`, `TestFinalisationBlockedMarkerCleanup`,
`TestRunFinalisationBashGrants`, `TestRunFinalisationPromptSlots`.

## HOW

- Original: all imports stay in use (`TaskTrackerFileNotFoundError`,
  `BLOCKED_FILE`, `Any` remain needed); remove only what the project's checks
  report as unused.
- No `pytestmark`, no file-local fixtures in the source file.

## ALGORITHM

```
count_before = collect-only count of test_finalisation.py   # expect 19
cut moved block from TestRunFinalisation (decorators included)
write new file: docstring, imports, copied _make_llm_response, class line + docstring, pasted block
assert collect counts: original 15, new 4 (sum == count_before)
```

If the counts or the block boundaries do not match this description, write one
line to `pr_info/.blocked.txt` and stop.

## DATA

- Collect-only (`--collect-only -q -n 0`): `test_finalisation.py` 15,
  `test_finalisation_commit_message.py` 4 (before: 19).
- Both files under 650 lines (`check_file_size(max_lines=650)`).

## Commit

`test(implement): split commit-message tests out of test_finalisation`
