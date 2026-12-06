# review-implementation review log 1

## Round 1 — 2026-12-06

**Findings**:

`src/mcp_coder/hub/core/rate_budget.py:31` — low — `utc_now()` repeats `engine._utc_now()` (`src/mcp_coder/hub/core/engine.py:73`), so the hub now has two identical UTC clock helpers; `engine.py` could import `rate_budget.utc_now` and drop its private copy.

**Decisions**:

tasks

- Remove the duplicate UTC clock helper: delete the private `_utc_now()` in `src/mcp_coder/hub/core/engine.py:73`, import `utc_now` from `mcp_coder.hub.core.rate_budget` in engine.py, and use it at every former `_utc_now()` call site. Update any tests that patch `engine._utc_now` so they patch the new import, then run pylint, mypy and pytest.

**Changes**:

applied
applied

## Round 2 — 2026-12-06

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
