# Step 5 — Split `claude/test_claude_cli_stream_mcp_guard.py` by code path

Read `pr_info/steps/summary.md` first ("How to move", "Verification").

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement
> step 5 only: move the blocking-path and parsing tests from
> `tests/llm/providers/claude/test_claude_cli_stream_mcp_guard.py` into a new
> `test_claude_code_cli_mcp_guard.py`, unchanged, copy `_make_mock_stream`,
> split the module docstring, and update the docstring of
> `test_claude_mcp_guard.py`. Pure move — follow the summary's "How to move"
> rules. Verify with the collect-only counts and
> `check_file_size(max_lines=650)` as described, then run the project's checks.
> One commit.

## WHERE

- `tests/llm/providers/claude/test_claude_cli_stream_mcp_guard.py` (modify)
- `tests/llm/providers/claude/test_claude_code_cli_mcp_guard.py` (create)
- `tests/llm/providers/claude/test_claude_mcp_guard.py` (docstring only)

## WHAT

**Move** (6 tests), in original order:

- `TestMcpServerGuardInAskClaude` (blocking path, `ask_claude_code_cli`)
- `TestInitMessageCapture` (parsing, #998)

**Copy** into the new file: `_make_mock_stream` (17 lines, unchanged).
Consolidating its copies into `claude/conftest.py` is out of scope.

**Stay** (11 tests): `_make_mock_stream`, `TestMcpServerGuardInStream`,
`TestStreamMcpGuard`, `TestStreamMcpGuardScoping`.

If any symbol named above is missing, write one line to `pr_info/.blocked.txt`
and stop.

## HOW

New file (no shebang):

```python
"""Tests for the Claude CLI MCP-availability guard on the blocking path.

Split from test_claude_cli_stream_mcp_guard.py to keep file sizes manageable.
Covers the guard behaviour in the blocking code path and the init-event
capture regression (#998). The streaming-path guard tests stay in
test_claude_cli_stream_mcp_guard.py; unit tests for the pure guard helpers
live in test_claude_mcp_guard.py.
"""

import json
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.providers.claude.claude_code_cli import (
    McpServersUnavailableError,
    ask_claude_code_cli,
    find_unavailable_mcp_servers,
    parse_stream_json_string,
)
from mcp_coder.utils.subprocess_runner import CommandResult

# then: _make_mock_stream, TestMcpServerGuardInAskClaude, TestInitMessageCapture
```

Original file:

- Imports: drop `tempfile`, `ask_claude_code_cli`,
  `find_unavailable_mcp_servers`, `parse_stream_json_string`. Keep `json`,
  `Path`, `MagicMock`, `patch`, `pytest`, `McpServersUnavailableError`,
  `ask_claude_code_cli_stream`, `StreamEvent`, `CommandResult`.
- Module docstring (keep the shebang line):

```python
"""Tests for the Claude CLI MCP-availability guard on the streaming path.

Split from test_claude_cli_stream_parsing.py to keep file sizes manageable.
Covers the guard behaviour in the streaming code path. The blocking path and
the init-event capture regression (#998) are tested in
test_claude_code_cli_mcp_guard.py. Unit tests for the pure guard helpers live
in test_claude_mcp_guard.py.
"""
```

`test_claude_mcp_guard.py` module docstring — replace only where the guard
tests live:

- before: "the guard behaviour inside the blocking and streaming code paths stays
  in test_claude_cli_stream_mcp_guard.py."
- after: "the guard behaviour inside the blocking code path is in
  test_claude_code_cli_mcp_guard.py, inside the streaming code path in
  test_claude_cli_stream_mcp_guard.py."

Re-wrap the paragraph as needed.

## ALGORITHM

```
count_before = collect-only(test_claude_cli_stream_mcp_guard.py)
create new file: docstring, imports, copy of _make_mock_stream
cut TestMcpServerGuardInAskClaude, TestInitMessageCapture → new file (same order)
update original's imports and docstring; update test_claude_mcp_guard.py docstring
assert collect-only(original) + collect-only(new) == count_before
```

## DATA

- Expected counts: 17 before → 11 (original) + 6 (new).
- Expected sizes: ~530 (original), ~240 (new). Both must be < 650; if not,
  write one line to `pr_info/.blocked.txt` and stop.

## Commit

`test(claude): split blocking-path MCP guard tests out of test_claude_cli_stream_mcp_guard`
