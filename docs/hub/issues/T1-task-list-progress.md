<!--
title: Hub: task-list progress for checklist issues
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement]
step: T1
depends_on: [H1]
blocks: []
-->

**Blocked by** {{H1}}. Part of epic {{EPIC}} (step T1, Phase 3).

Placeholder: details follow after discussion.

## Purpose

Some issues are task lists rather than work items, e.g. the general chore list #544: their body holds checkbox tasks (`- [ ]` / `- [x]`), not sub-issues. After this issue the hub shows how many tasks such an issue has and how many are still open.

## Scope

- To be defined after discussion. Starting point: a pure parser counting `- [ ]` and `- [x]` items in the cached issue body, a row-assessment contributor that adds "N open of M tasks", following H1's extension points.

## Requirements covered

- R-110 — task-list issues show total and open checkbox tasks from the issue body.

## Out of scope

- Epic progress from sub-issues (F5).

## Acceptance criteria

- To be defined after discussion.

## Decisions

- Open, to discuss: which issues count as task lists (label, epic-flagged issues without sub-issues, any body with checkboxes); where the count shows (column, tooltip, progress like epics).

## Dependencies / references

- Read first: docs/hub/requirements.md (R-110, R-13), docs/hub/architecture.md (§3 Extension points).
- Epic {{EPIC}}; depends on {{H1}}.
