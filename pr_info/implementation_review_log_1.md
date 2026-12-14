# review-implementation review log 1

## Round 1 — 2026-12-14

**Findings**:

`src/mcp_coder/hub/core/diagnostics.py:439` — low — `links.components` and `links.headers` hold every open cached issue, including one-issue groups (`d: d` / `d: None` in the test fixture). On a large cache this adds a few lines per issue, which works against the size goal. Unlike `members`, these two are not limited to groups with a shown row (or to groups with more than one member). Decision 7 only limits `members`, so this follows the issue as written.

**Decisions**:

dismiss

**Changes**:

dismiss
