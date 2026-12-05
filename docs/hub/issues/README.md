# Hub — issue drafts

Drafts of the epic and its sub-issues from [implementation-plan.md](../implementation-plan.md). All are on GitHub (epic MarcusJellinghaus/mcp_coder#1561, label `hub`); the Index maps each step to its issue. The GitHub issues are now the source of truth: edit them there, not here.

## Files

One file per issue: `<step>-<slug>.md`. `epic.md` is the epic itself.

## Format

```markdown
<!--
title: <issue title>
repo: MarcusJellinghaus/mcp_coder | MarcusJellinghaus/mcp-workspace
labels: [<existing labels only>]
step: <step id>
depends_on: [<step ids>]
blocks: [<step ids>]
-->

**Blocked by** <step ids, or "nothing">. Part of epic {{EPIC}} (step <id>).

## Purpose
<problem in user terms; what is usable after this issue>

## Scope
<what is new, where: modules, files, functions; the existing function / module reused is named, not re-described; a change to existing behaviour is marked with its reason (D-94)>

## Requirements covered
<R-nn / N-nn / W-n with one line each>

## Out of scope
<what, and which step covers it>

## Acceptance criteria
- [ ] ...

## Decisions
<decisions from docs/hub/open-decisions.md that apply; open ones to settle in analysis>

## Dependencies / references
- Read first: docs/hub/requirements.md, docs/hub/architecture.md (sections …), docs/hub/data-model.md (types and fields the step touches)
- Epic {{EPIC}}; depends on …; blocks …
```

Placeholders: `{{EPIC}}` and `{{G1}}`-style step references are replaced with `owner/repo#N` when pushed.

## Push procedure

1. Create `epic.md` first (label `Epic`, or `Overview` until G4 has created `Epic`).
2. Create the sub-issues in wave order; record each step → issue number.
3. Replace `{{EPIC}}` and `{{<step>}}` placeholders with full `owner/repo#N` references and edit the bodies.
4. Link mcp_coder issues as sub-issues of the epic; mcp-workspace issues get the epic link on their first line only.
5. Set native "blocked by" links from each `depends_on` list.
6. Fill the issue numbers into the epic's order table.

No assignees (assigning starts a vscodeclaude session).

## Index

Step IDs: `G` groundwork, `MW` mcp-workspace (delivering items `W-n` of [mcp-workspace-improvements.md](../mcp-workspace-improvements.md)), `S` analysed-awaiting-blocker status, `H` hub core (`H1a`) and window (`H1b`), `F` hub features, `P` Phase 2 clean-up, `T` Phase 3 further features.

| Step | Issue | File | Repo | Depends on | Blocks |
|---|---|---|---|---|---|
| Epic | MarcusJellinghaus/mcp_coder#1561 | [epic.md](epic.md) | mcp_coder | — | — |
| G0 | MarcusJellinghaus/mcp_coder#1562 | [G0-architecture-contracts.md](G0-architecture-contracts.md) | mcp_coder | — | G1, H1a |
| G1 | MarcusJellinghaus/mcp_coder#1563 | [G1-coordinator-to-workflows.md](G1-coordinator-to-workflows.md) | mcp_coder | G0 | F2, G6 |
| G2 | MarcusJellinghaus/mcp_coder#1564 | [G2-vscodeclaude-orchestration-to-workflows.md](G2-vscodeclaude-orchestration-to-workflows.md) | mcp_coder | — | H1a |
| G3 | MarcusJellinghaus/mcp_coder#1565 | [G3-pr-health-read-only-assess.md](G3-pr-health-read-only-assess.md) | mcp_coder | — | F3 |
| G4 | MarcusJellinghaus/mcp_coder#1566 | [G4-epic-label.md](G4-epic-label.md) | mcp_coder | — | F5, P3 |
| G5 | MarcusJellinghaus/mcp_coder#1567 | [G5-jenkins-operations-hub-data.md](G5-jenkins-operations-hub-data.md) | mcp_coder | — | F2 |
| MW1 | MarcusJellinghaus/mcp-workspace#450 | [MW1-issue-cache-links-and-single-refresh.md](MW1-issue-cache-links-and-single-refresh.md) | mcp-workspace | — | F2, F5, F7 |
| MW2 | MarcusJellinghaus/mcp-workspace#451 | [MW2-cache-file-lock.md](MW2-cache-file-lock.md) | mcp-workspace | — | H1b, G6 |
| MW3 | MarcusJellinghaus/mcp-workspace#452 | [MW3-rate-limit-budget-and-label-timeline.md](MW3-rate-limit-budget-and-label-timeline.md) | mcp-workspace | — | F10, F14 (F3 soft) |
| S1 | MarcusJellinghaus/mcp_coder#1568 | [S1-analysed-awaiting-blocker.md](S1-analysed-awaiting-blocker.md) | mcp_coder | — | G6, F13 |
| H1a | MarcusJellinghaus/mcp_coder#1569 | [H1a-hub-core.md](H1a-hub-core.md) | mcp_coder | G0, G2 | H1b, F1–F5, F7, F14, T1 |
| G6 | MarcusJellinghaus/mcp_coder#1570 | [G6-coordinator-dispatch-lock-and-gate.md](G6-coordinator-dispatch-lock-and-gate.md) | mcp_coder | G1, MW2, S1 | F4, F13 |
| H1b | MarcusJellinghaus/mcp_coder#1571 | [H1b-hub-window.md](H1b-hub-window.md) | mcp_coder | H1a, MW2 | F6, F8, F10, F11, F12, P1 |
| F1 | MarcusJellinghaus/mcp_coder#1572 | [F1-launch-interactive.md](F1-launch-interactive.md) | mcp_coder | H1a | F13, P1 |
| F2 | MarcusJellinghaus/mcp_coder#1573 | [F2-jenkins.md](F2-jenkins.md) | mcp_coder | H1a, G1, G5, MW1 | F10, F15 |
| F3 | MarcusJellinghaus/mcp_coder#1574 | [F3-pr-column-attention.md](F3-pr-column-attention.md) | mcp_coder | H1a, G3 (MW3 soft) | F9, F11 |
| F4 | MarcusJellinghaus/mcp_coder#1575 | [F4-launch-bot.md](F4-launch-bot.md) | mcp_coder | H1a, G6 | P2 |
| F5 | MarcusJellinghaus/mcp_coder#1576 | [F5-work-groups.md](F5-work-groups.md) | mcp_coder | H1a, G4, MW1 | F13 |
| F7 | MarcusJellinghaus/mcp_coder#1577 | [F7-row-actions.md](F7-row-actions.md) | mcp_coder | H1a, MW1 | — |
| F14 | MarcusJellinghaus/mcp_coder#1578 | [F14-rate-limit-budget.md](F14-rate-limit-budget.md) | mcp_coder | H1a, MW3 | — |
| F6 | MarcusJellinghaus/mcp_coder#1579 | [F6-log-view.md](F6-log-view.md) | mcp_coder | H1b | — |
| F8 | MarcusJellinghaus/mcp_coder#1580 | [F8-column-filters.md](F8-column-filters.md) | mcp_coder | H1b | — |
| F9 | MarcusJellinghaus/mcp_coder#1582 | [F9-merge-button.md](F9-merge-button.md) | mcp_coder | F3 | — |
| F10 | MarcusJellinghaus/mcp_coder#1583 | [F10-issue-history.md](F10-issue-history.md) | mcp_coder | F2, MW3, H1b | — |
| F11 | MarcusJellinghaus/mcp_coder#1584 | [F11-background-use.md](F11-background-use.md) | mcp_coder | F3, H1b | — |
| F12 | MarcusJellinghaus/mcp_coder#1581 | [F12-per-repo-extras.md](F12-per-repo-extras.md) | mcp_coder | H1b | — |
| F13 | MarcusJellinghaus/mcp_coder#1585 | [F13-awaiting-blocker-in-hub.md](F13-awaiting-blocker-in-hub.md) | mcp_coder | F1, F5, G6, S1 | — |
| F15 | MarcusJellinghaus/mcp_coder#1586 | [F15-jenkins-watch-shared-stuck-rule.md](F15-jenkins-watch-shared-stuck-rule.md) | mcp_coder | F2 | — |
| P1 | MarcusJellinghaus/mcp_coder#1587 | [P1-remove-vscodeclaude-cli.md](P1-remove-vscodeclaude-cli.md) | mcp_coder | F1, H1b | — |
| P2 | MarcusJellinghaus/mcp_coder#1588 | [P2-retire-scheduled-coordinator.md](P2-retire-scheduled-coordinator.md) | mcp_coder | F4 | — |
| P3 | MarcusJellinghaus/mcp_coder#1589 | [P3-remove-overview-label.md](P3-remove-overview-label.md) | mcp_coder + all repos | G4 | — |
| T1 | MarcusJellinghaus/mcp_coder#1590 | [T1-task-list-progress.md](T1-task-list-progress.md) | mcp_coder | H1a | — |
