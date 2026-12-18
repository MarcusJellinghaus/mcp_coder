# review-implementation review log 1

## Round 1 — 2026-12-18

**Findings**:

`src/mcp_coder/hub/core/actions/dependency_chart.py:96` — low — Every chart open repeats `list_sub_issues` (1 issue fetch plus at least 1 page) for each open epic with known `sub_issues`. This happens even when the epic has no closed child, or when every closed child already has a title from `snapshot.issues` or `DONE_TITLES`. Filtering `epics` to those with a done child that has no title would save the request quota while keeping the "titles on demand" behaviour.

**Decisions**:

dismiss

**Changes**:

dismiss
