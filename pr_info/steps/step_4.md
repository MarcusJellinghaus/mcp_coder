# Step 4 — Split usage tests out of `test_langchain_agent_streaming.py`

Read `pr_info/steps/summary.md` first ("How to move", "Verification").

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement
> step 4 only: move `_make_ai_message_with_usage` and `TestRunAgentStreamUsage`
> from `tests/llm/providers/langchain/test_langchain_agent_streaming.py` into a
> new `test_langchain_agent_streaming_usage.py`, unchanged, and fix the stale
> size sentence in `test_langchain_agent_stream_history.py`. Pure move —
> follow the summary's "How to move" rules. Verify with the collect-only
> counts and `check_file_size(max_lines=650)` as described, then run the
> project's checks. One commit.

## WHERE

- `tests/llm/providers/langchain/test_langchain_agent_streaming.py` (modify)
- `tests/llm/providers/langchain/test_langchain_agent_streaming_usage.py` (create)
- `tests/llm/providers/langchain/test_langchain_agent_stream_history.py` (docstring only)

## WHAT

**Move** (3 tests), in order:

- `_make_ai_message_with_usage(content: str, usage_metadata: dict[str, object] | None = None) -> object`
- `TestRunAgentStreamUsage`

**Stay**: `_AGENT_MOD_PATH`, `_STORAGE_MOD_PATH`, `_RaisingAsyncIter`,
`_patch_run_agent_stream`, `TestRunAgentStream` (12 tests).
`_patch_run_agent_stream` and `_RaisingAsyncIter` must stay: siblings
(`test_langchain_agent_stream_history.py`,
`test_langchain_agent_streaming_tool_output.py`) import them, and
`test_error_propagation` uses `_RaisingAsyncIter`.

Do not rename the original file. Do not merge into
`test_langchain_agent_usage.py` (it has a `_make_ai_message_with_usage` with a
different signature and tests `run_agent`).

If any symbol named above is missing, write one line to `pr_info/.blocked.txt`
and stop.

## HOW

New file header (imports `_patch_run_agent_stream` from the original, as the
siblings do):

```python
"""Tests for token usage in the done event of run_agent_stream()."""

from unittest.mock import MagicMock

from tests.llm.providers.langchain.test_langchain_agent_streaming import (
    _patch_run_agent_stream,
)
```

Original file: no import changes expected (everything it imports is still used
by `TestRunAgentStream`); remove any import the checks report as unused.

`test_langchain_agent_stream_history.py` module docstring — replace only the
stale size reason:

- before: "(which covers event mapping) because that file is already close to the
  CI-enforced 750-line file-size gate."
- after: "(which covers event mapping) to keep file sizes manageable."

Re-wrap the paragraph as needed.

## ALGORITHM

```
count_before = collect-only(test_langchain_agent_streaming.py)
create new file with header above
cut _make_ai_message_with_usage + TestRunAgentStreamUsage → new file (same order)
fix the stream_history docstring
assert collect-only(original) + collect-only(new) == count_before
```

## DATA

- Expected counts: 15 before → 12 (original) + 3 (new).
- Expected sizes: ~538 (original), ~140 (new). Both must be < 650; if not,
  write one line to `pr_info/.blocked.txt` and stop.

## Commit

`test(langchain): split usage tests out of test_langchain_agent_streaming`
