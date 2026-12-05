<!--
title: Hub: Tasks column with open / total checkbox tasks
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement]
step: T1
depends_on: [H1a]
blocks: []
-->

**Blocked by** {{H1a}}. Part of epic {{EPIC}} (step T1, Phase 3).

## Purpose

Some issues are task lists rather than work items, e.g. the general chore list #544: their progress is in checkboxes in the body, not in sub-issues. After this issue the hub can show, for any issue, how many checkbox tasks are open out of the total.

## Scope

- Pure parser in `hub/core` (`count_tasks(body) -> TaskCount(open, total) | None`): counts GitHub task-list items `- [ ]`, `- [x]`, `- [X]` (also `*` / `+` bullets, indented items); ignores checkboxes inside fenced code blocks. `None` when the body has none.
- Row-assessment contributor adding the count to `RowView`, from the cached `body` field: no extra GitHub call.
- `ColumnSpec` "Tasks" in `hub/core/columns/tasks.py` (pure, H1a's registry) with `default_visible=False` (shown via the header's column chooser, R-14); text `5 open / 12`, `done / 12` when none are open, empty without checkboxes; sorts by open count.
- Tooltip: the first few open task lines.

## Requirements covered

- R-110 — Tasks column, hidden by default, open / total checkbox tasks for every issue with at least one checkbox.

## Out of scope

- Epic progress from sub-issues (F5).
- Ticking tasks from the hub (GitHub does that).

## Acceptance criteria

- [ ] Parser unit tests: plain, nested and mixed-bullet lists, upper-case `X`, code fences, bodies without checkboxes, empty body.
- [ ] Tasks column is hidden on first start, can be shown from the header menu, and its visibility is remembered (`hub.json`).
- [ ] Count updates when the issue cache refreshes a changed body.
- [ ] No GitHub calls added.
- [ ] Tasks column text / sort key / tooltip tested as pure functions; one `hub_ui_integration` test: the column is hidden by default and shown from the header menu on a scripted snapshot (H1b fixtures).

## Decisions

- D-21: all issues with at least one checkbox, shown in a column hidden by default; no label needed. Rejected: a `tasklist` label flag (label upkeep), only-once-ticked (hides fresh chore lists).

## Dependencies / references

- Read first: docs/hub/requirements.md (R-14, R-110), docs/hub/architecture.md (§3 Extension points).
- Epic {{EPIC}}; depends on {{H1a}} (`default_visible` on `ColumnSpec`); the column chooser and the UI test fixtures are {{H1b}}'s.
