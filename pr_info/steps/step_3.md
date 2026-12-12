# Step 3 — Move the approval agent harness out of `test_approval_integration.py`

Read `pr_info/steps/summary.md` first ("How to move", "Verification").

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement
> step 3 only: move the harness (constants through `_allow`) from
> `tests/llm/providers/langchain/test_approval_integration.py` into a new
> non-test module `approval_agent_harness.py`, unchanged, together with the
> part of the module docstring that explains it. The six tests stay. Pure move
> — follow the summary's "How to move" rules. Verify with the collect-only
> counts and `check_file_size(max_lines=650)` as described, then run the
> project's checks. One commit.

## WHERE

- `tests/llm/providers/langchain/test_approval_integration.py` (modify)
- `tests/llm/providers/langchain/approval_agent_harness.py` (create; not a
  test module, not collected)

Not into `approval_harness.py` (183 → ~630 lines, too close to 650).

## WHAT

**Move** to the harness, unchanged and in order — everything from the
constants down to and including `_allow`, with its section comments
(`# --- the adapter request shape ---`, `# --- building blocks ---`,
`# --- the turn driver ---`):

- constants `_MOD_LC`, `_AGENT_MODE`, `_MOD_AGENT`, `_SERVER`, `_UNGATED`,
  `_JOIN_TIMEOUT`, `_EVENT_TIMEOUT`, `_REAL_HOME` (with their `#:` comments)
- `_Runtime`, `_Request`, `_ToolLog`
- `_provider_config`, `_make_gateway`, `_make_mcp_shaped_tool`,
  `_make_two_call_model`, `_make_looping_model`, `_patched_provider`
- `_Live`, `_consume`, `_run_gated_turn`, `_allow`

**Stay**: the six `test_*` functions with their `# --- N. ... ---` comments.

If any symbol named above is missing, write one line to `pr_info/.blocked.txt`
and stop.

Constraints:

- Keep the `_`-names; do not rename anything.
- `_REAL_HOME = Path.home()` stays module-level in the harness (evaluated at
  import, before any `_tmp_home` redirect).
- The harness keeps `from __future__ import annotations`: the comment at
  `_make_mcp_shaped_tool` relies on string annotations.
- Comments in the moved code that say "this module" stay as they are.
- The harness's asserts already carry messages; do not add
  `register_assert_rewrite`.

## HOW

### Module docstring split

The current docstring has five paragraphs.

- `test_approval_integration.py` keeps paragraph 1 only (the title line
  through "...which is the two-loop topology the whole design exists for.").
- The harness docstring is a new summary line plus a pointer sentence,
  followed by paragraphs 2–5 **verbatim** ("**Why the tool is ... MCP-shaped**",
  "``tool_call_id`` is **injected by langchain** ...", "Session storage goes
  to ``tmp_path`` ...", "Every ``pytest.importorskip`` ..."):

```python
"""Agent-path harness for the end-to-end in-band approval tests (#1045, Step 11).

Not named ``test_*``, so pytest does not collect it; the tests live in
``test_approval_integration.py``.

<paragraphs 2-5 of the original docstring, unchanged>
"""
```

### Harness imports

```python
from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any
from unittest.mock import patch
from uuid import uuid4

import pytest

from mcp_coder.icoder.permissions.approval import ApprovalDecision, ApprovalEngine
from mcp_coder.icoder.permissions.gateway import LangchainEnforcementGateway
from mcp_coder.icoder.permissions.model import (
    Matcher,
    PermissionConfig,
    Policy,
    Rule,
)
from mcp_coder.llm.types import StreamEvent
from tests.langchain_doubles import make_scripted_chat_model
from tests.llm.providers.langchain.approval_harness import (
    TOOL_NAME,
    make_fake_chat_model,
    require_real_langchain,
    wait_for,
)
```

### Test file imports

```python
from __future__ import annotations

import threading
import time
from collections.abc import Generator
from typing import Any, cast
from uuid import uuid4

import pytest

from mcp_coder.icoder.permissions.approval import ApprovalDecision, ApprovalEngine
from mcp_coder.icoder.permissions.gateway import _DENY_USER
from mcp_coder.llm.types import StreamEvent
from tests.llm.providers.langchain.approval_agent_harness import (
    _EVENT_TIMEOUT,
    _UNGATED,
    _allow,
    _Live,
    _make_gateway,
    _make_looping_model,
    _make_mcp_shaped_tool,
    _make_two_call_model,
    _patched_provider,
    _provider_config,
    _run_gated_turn,
    _ToolLog,
)
from tests.llm.providers.langchain.approval_harness import (
    TOOL_NAME,
    require_real_langchain,
    wait_for,
)
```

Import order inside the blocks is whatever the project formatter produces.

## ALGORITHM

```
count_before = collect-only(test_approval_integration.py)
create approval_agent_harness.py: new docstring + paragraphs 2-5, imports above
cut constants .. _allow (with section comments) → harness (same order)
trim the test file's docstring to paragraph 1; replace its imports with the block above
assert collect-only(test_approval_integration.py) == count_before
```

## DATA

- Expected counts: 6 before → 6 after (the harness has no tests).
- Expected sizes: ~285 (test file), ~450 (harness). Both must be < 650; if
  not, write one line to `pr_info/.blocked.txt` and stop.

## Commit

`test(langchain): move the approval agent harness out of test_approval_integration`
