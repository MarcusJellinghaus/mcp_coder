# Step 1 — Split `tests/workflows/review/test_handoff_route.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`).
> This is a pure move of whole top-level blocks by hand. Copy every moved block verbatim and change nothing inside it.
> Allowed edits: import lines, the module docstrings given below, and the one docstring line in `test_handoff.py`.
> Produce exactly one commit.

## Precondition

Re-read `tests/workflows/review/test_handoff_route.py` and collect it (`--collect-only -q`) with no `markers=` argument (or `markers=[]`): the unit marker filter deselects the `git_integration` test and shows 50.
If it does not collect exactly 51 tests, or the blocks named below are missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `tests/workflows/review/test_handoff_fail.py`
- Create `tests/workflows/review/test_handoff_route_round_log.py`
- Modify `tests/workflows/review/test_handoff_route.py`
- Modify `tests/workflows/review/test_handoff.py` (module docstring only)

All files stay in `tests/workflows/review/`, so the autouse `_branch_head` from `review/conftest.py` keeps applying to the `_fail` tests.

## WHAT (blocks to move; line numbers as of planning, re-check)

1. To `test_handoff_fail.py`, from the `# --- _fail (details param) ---` comment (~L575) to the end of the file:
   - `_capture_fail_comment(monkeypatch, tmp_path, reason="general", config: ReviewConfig = REVIEW_PLAN, **kwargs) -> str`
   - `test_fail_renders_structured_comment`, `test_fail_details_replace_the_reason_sentence`, `test_fail_without_details_uses_the_reason_sentence`, `test_fail_pre_loop_stage_is_the_lane_name`, `test_fail_unknown_reason_falls_back_to_general`, `test_fail_auth_reason_renders_auth_category`
2. To `test_handoff_route_round_log.py` (~L460–572), keeping the decorator:
   - `test_route_leaves_unrelated_dirty_files_uncommitted`
   - `@pytest.mark.git_integration` + `test_route_lands_the_round_log_over_an_unrelated_staged_file`
3. Everything else stays in `test_handoff_route.py`: the `routed` fixture, the route tests, `_FILES`, `_rebase_outcome`, `_rebase_comment`, the rebase hand-off tests and the route gating tests.

## HOW (imports)

`test_handoff_fail.py`:
```python
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflows.review import handoff
from mcp_coder.workflows.review.config import (
    REVIEW_IMPLEMENTATION,
    REVIEW_PLAN,
    ReviewConfig,
)
from mcp_coder.workflows.review.verdict import Verdict
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE
```

`test_handoff_route_round_log.py`:
```python
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from git import Repo

from mcp_coder.mcp_workspace_git import get_full_status
from mcp_coder.workflows.review import handoff
from mcp_coder.workflows.review.config import REVIEW_PLAN
```

`test_handoff_route.py`: drop `Repo`, `LLMAuthError`, `get_full_status`, `ReviewConfig`, `Verdict` and `AUTH_HINT, AUTH_MESSAGE`. Keep `logging`, `time`, `Path`, `SimpleNamespace`, `MagicMock`, `pytest`, the `rebase` imports, `handoff`, `REVIEW_IMPLEMENTATION` and `REVIEW_PLAN`.

## Docstrings

`test_handoff_route.py`: keep the text but drop the `_fail` part:
```
"""Step 6 — handoff routing tests (``_route_to_human``).

``_route_to_human`` must flush the round log, post a gated structured
``## ❌ <Lane> Handed Off`` comment, transition to the escalate label, and
return ``0``. Rebase hand-offs take their fields from ``_REBASE_HANDOFF``.

The ``_flush_round_log`` helper these exercise is covered on its own in
``test_handoff.py``.
"""
```

`test_handoff_fail.py`:
```
"""Step 6 — handoff failure tests (``_fail``).

``_fail`` renders the structured ``## ❌ <Lane> Failed`` comment; ``details``,
when given, replaces the reason's default Error sentence.
"""
```

`test_handoff_route_round_log.py`:
```
"""Step 6 — handoff routing tests: ``_route_to_human`` lands the round log alone.

The ``_flush_round_log`` helper these exercise is covered on its own in
``test_handoff.py``.
"""
```

`test_handoff.py`: the docstring says `_route_to_human` and `_fail` are covered in ``test_handoff_route.py``. Change only the file names so it reads "covered in ``test_handoff_route.py`` and ``test_handoff_fail.py``."

## ALGORITHM

```
read test_handoff_route.py; record collect-only count (51)
write test_handoff_fail.py  = docstring + imports + _fail block (verbatim)
write test_handoff_route_round_log.py = docstring + imports + 2 round-log tests (verbatim)
delete both blocks from test_handoff_route.py; trim its imports and docstring
edit the file-name line in test_handoff.py's docstring
verify counts 43 + 2 + 6 == 51, marker kept, sizes < 650, checks green; commit
```

## DATA / verification

- Collect-only, with no `markers=` argument (or `markers=[]`) so `test_route_lands_the_round_log_over_an_unrelated_staged_file` is not deselected: `test_handoff_route.py` 43, `test_handoff_route_round_log.py` 2, `test_handoff_fail.py` 6 (sum 51).
- The `git_integration` marker run must select `test_route_lands_the_round_log_over_an_unrelated_staged_file` and pass.
- `check_file_size(max_lines=650)` reports none of the four files.
- Run the project's checks for the changed test files.

Commit message: `test(review): split test_handoff_route into _fail and round-log files`
