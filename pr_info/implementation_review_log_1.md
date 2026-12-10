# review-implementation review log 1

## Round 1 — 2026-12-11

**Findings**:

`src/mcp_coder/hub/core/ui_registry.py:72` — low — The issue says menu and action orders are to be chosen after #1721 lands, but #1721 (PR #1739) is still open. The new View entry takes order 30, and `CLEAR_MERGED`/`DISMISS_MERGED` take orders 25/128 (`src/mcp_coder/hub/core/actions/kept_merged.py:77`). #1721 adds its own View `MenuEntry` ("Add favourite…") plus new actions, so whichever PR merges second has to re-check these orders and the `MENU_ENTRIES`/`ACTIONS` test pins.

**Decisions**:

dismiss

**Changes**:

dismiss
