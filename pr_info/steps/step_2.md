# Step 2 — Split `test_langchain_streaming.py` by mode

Read `pr_info/steps/summary.md` first ("How to move", "Verification").

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement
> step 2 only: move the agent-mode tests and helpers from
> `tests/llm/providers/langchain/test_langchain_streaming.py` into a new
> `test_langchain_streaming_agent.py`, unchanged, copying only the shared
> helpers each file uses. Pure move — follow the summary's "How to move"
> rules. Verify with the collect-only counts and
> `check_file_size(max_lines=650)` as described, then run the project's checks.
> One commit.

## WHERE

- `tests/llm/providers/langchain/test_langchain_streaming.py` (modify)
- `tests/llm/providers/langchain/test_langchain_streaming_agent.py` (create)

## WHAT

**Move** to the new file (12 tests), in original order:

- `_RaisingAsyncIter` (used only by agent-mode tests — move, don't copy)
- the `# --- Helpers for agent stream tests ---` section:
  `_mock_agent_stream_events`, `_patch_ask_agent_stream`
- `TestAskLangchainStreamAgentReal`
- `TestAskLangchainStreamAgentAuthError`
- `TestAskLangchainStreamAgentTimeouts`
- `TestAskLangchainStreamToolsPassthrough` (all three tests, including the
  text-mode `test_tools_not_passed_to_text_mode`)

**Copy** into the new file (they also stay in the original):
`_MOD_LC`, `_TEXT`, `_AGENT_MODE`, `_ENTRY`, `_make_config`, `_mock_chunk`.

**Stay** in the original (10 tests): `TestAskLangchainStreamTextYieldsDeltas`,
`...TextYieldsRawLines`, `...TextYieldsDone`, `...TextStoresHistory`,
`TestAskLangchainStreamRoutesToText`, `TestAskLangchainStreamErrorHandling`,
`_mock_chunk_with_usage`, `TestAskLangchainStreamTextUsage`,
`TestAskTextStreamUsageFlowsToRawResponse`; helpers `_MOD_LC`, `_TEXT`,
`_ENTRY`, `_make_config`, `_mock_chunk`.

**Delete** from the original: `_AGENT_MODE` (no longer used there).

If any symbol named above is missing, write one line to `pr_info/.blocked.txt`
and stop.

## HOW

New file header and layout:

```python
"""Tests for ask_langchain_stream / _ask_agent_stream (agent mode) in langchain provider."""

import asyncio
import threading
from collections.abc import AsyncIterator, Generator
from contextlib import AbstractContextManager, contextmanager
from unittest.mock import MagicMock, patch

import pytest

_MOD_LC = "mcp_coder.llm.providers.langchain"
_TEXT = f"{_MOD_LC}._text"
_AGENT_MODE = f"{_MOD_LC}._agent_mode"
_ENTRY = f"{_MOD_LC}._entry"

# then, in this order: _RaisingAsyncIter, _make_config, _mock_chunk,
# the "Helpers for agent stream tests" section, the four test classes
```

Original file imports after the move: `json`, `MagicMock`, `patch`, `pytest`
(drop `asyncio`, `threading`, `AsyncIterator`, `Generator`,
`AbstractContextManager`, `contextmanager`). Module docstring unchanged.

## ALGORITHM

```
count_before = collect-only(test_langchain_streaming.py)
create new file: header, constants, copies of _make_config/_mock_chunk
cut _RaisingAsyncIter, agent helper section, 4 agent classes → new file (same order)
delete _AGENT_MODE and the unused imports from the original
assert collect-only(original) + collect-only(new) == count_before
```

## DATA

- Expected counts: 22 before → 10 (original) + 12 (new).
- Expected sizes: ~345 (original), ~410 (new). Both must be < 650; if not,
  write one line to `pr_info/.blocked.txt` and stop.

## Commit

`test(langchain): split agent-mode tests out of test_langchain_streaming`
