# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

tests/hub/core/assess/test_awaiting_blocker.py:226 — low — no table case where `blocked_by_open` is larger than the known open refs (e.g. 1 key, count 3 → "waiting on #2 +2"), so the count side of the K = max(`blocked_by_open`, open refs) − shown rule in `_waiting` (`src/mcp_coder/hub/core/assess/awaiting_blocker.py:44`) is untested; `more_than_3` only covers truncation where count equals the number of keys.

**Decisions**:

tasks

- Add a table case to tests/hub/core/assess/test_awaiting_blocker.py (next to `more_than_3`, around line 226) where `blocked_by_open` exceeds the number of known open refs, e.g. one open ref key #2 with blocked_by_open=3, and assert the rendered text is "waiting on #2 +2". This covers the count side of K = max(blocked_by_open, open refs) − shown in `_waiting` (src/mcp_coder/hub/core/assess/awaiting_blocker.py:44).

**Changes**:

applied
applied

## Round 2 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
