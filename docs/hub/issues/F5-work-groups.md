<!--
title: Hub: work groups, hold reasons, epic progress and priority
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, github issue]
step: F5
depends_on: [H1, G4, MW1]
blocks: [F13]
-->

**Blocked by** {{H1}}, {{G4}}, {{MW1}} (mcp-workspace). Part of epic {{EPIC}} (step F5).

## Purpose

The flat table doesn't show which issues belong together, why an issue doesn't move, or what to start next. After this issue rows are grouped by epic and "blocked by" chain across repos, held issues say why, epics show "3 of 10 done", the next issue in an epic is highlighted, and the default order puts what needs me first.

## Scope

### Data

- Links from MW1's cache fields on `IssueData`: `sub_issues_total`, `sub_issues_completed`, `sub_issues` (on parents), `parent` (on children, only if MW1's live test finds it in the list payload; else derived from `sub_issues`), `blocked_by` (refs: `repo_full_name`, `number`, `state`). No `blocking` list (D-17); `blocking_total` (count) already exists.
- Read from H1's context facts (`HubSnapshot.issues`: every cached issue of the shown repos), not only from rows. The cache also holds closed issues (the incremental refresh lists `state="all"`; only the full refresh clears them): closed issues are never graph nodes nor inversion sources; they only resolve a ref's state.
- Types and fields: [data-model.md](../data-model.md) §1 (`GroupKey`), §3 (`LinkIndex`), §4.4, §4.5, §4.9.
- Epic labels: G4's loader exposes ignore-label metadata (name, colour, description, `epic`). MW1 lists sub-issues for every parent (`sub_issues_total > 0`) on its own, so no epic list is passed to mcp-workspace; the flag only decides which parents the hub shows as epics.
- The blocking side ("blocks #M") is derived in the `LinkIndex` by inverting the `blocked_by` refs of the open cached issues of all shown repos (`blocking_total` is not used); mcp-workspace does not re-read blockers, so its own `blocking` data would go stale.

### Link index — `hub/core/links.py` (pure, H1's layer-2a slot)

- Built once per publish **before** the row selectors, from `HubSnapshot.issues`: the graph of **open** cached issues of the shown repos. Edges: parent → child, blocker → blocked. Connected components across repos (union-find on `IssueKey`); refs into repos that aren't configured or shown stay refs (tooltip text only).
- Also holds: the inverted `blocking` per issue (from the open issues' `blocked_by`), parents, epics (`sub_issues_total > 0`), next-in-epic, and a stable `GroupKey` per component: the epic when the component has exactly one, else its smallest open member key. The key changes only when membership changes.

### Work groups — `hub/core/groups.py` (pure)

- **Row selector** `hub/core/rows/epic_context.py` (H1's `ROW_SELECTORS`, one line): reads the `LinkIndex` and adds as context rows (`RowView.context`) the epic of every component that has a row (epics usually have no status label and no assignee, so H1's `active` selector misses them) and sleeping next-in-epic issues (status 01, unassigned). Context rows get no next action and no launch.
- The grouper maps the rows (active plus context) onto the `LinkIndex` components; it computes no graph itself. `GroupNode.key` = the component's `GroupKey`.
- Group header: the epic (any issue with `sub_issues_total > 0`, with or without an `epic: true` label); for a chain without an epic, the chain head (blocks others, not blocked). An epic-flagged issue without sub-issues (`sub_issues_total == 0`, e.g. `Overview` tracking lists like #544) is an ordinary row: no group, no progress (D-20). Several epics in one component: the highest-priority one is the header, the others are members with their own progress. The header can change between snapshots; the key does not.
- One level deep (R-12). Standalone issues are groups of one, rendered as plain rows.
- Registered as H1's `GROUPER` (`WorkGroupGrouper` replaces `FlatGrouper`, one line); H1's one-level tree model renders it and greys `context` / `filtered` rows, so `hub/ui` needs no change.
- An epic's own `Epic` / `Overview` label is an ignore label but not a hold reason for its header row: the hold contributor skips `epic: true` labels on rows that head a group.

### Contributors (`hub/core/assess/`)

- `hold.py`: reasons from `workflow_utils.issue_helpers.ignore_reasons(labels, has_open_blocker, ignore_labels)`. Each label reason carries name, colour and description from G4's metadata; `BLOCKED_BY_DEPENDENCY` is replaced by one line per open blocker, "blocked by #N (owner/repo)". Tooltip also lists "blocks #M, #K". Row shows a held marker (`RowView.held`); held rows get no next action from other contributors (R-21).
- `epic.py`: progress "3 of 10 done" from `sub_issues_completed` / `sub_issues_total` on epic rows, only when `sub_issues_total > 0`. **Next in epic**: open sub-issue without open blockers and not started (status `01` or no status label), `RowView.highlight`; several may qualify (parallel, R-22). A sleeping next-in-epic issue (status 01, unassigned, normally hidden) comes in through the `epic_context` selector and is shown greyed under its epic, because it is the answer to "what next".
- `priority.py`: sort key (R-23, D-12 proposal below).

### Priority (D-12, proposal: global rules only)

| Rank | Rows |
|---|---|
| 1 | Waiting on me: a status with `vscodeclaude.commands` (session-eligible) and without `failure`, not held. Not `human_action` alone: `status-10:pr-created` and `status-99:merged` are `human_action` but need no session |
| 2 | Failure statuses: `"failure": true` |
| 3 | Blocking others: open issues that the inverted `blocked_by` refs of open issues show as blocking (more blocked first). Not `blocking_total`: it counts closed blocked issues and goes stale (blockers are never re-read, MW1) |
| 4 | Next in epic |
| 5 | Everything else (bot work, held) |

Ties: oldest `updated_at` first, then repo config order, then number. Groups sort by their best member; members sort within the group. A clicked column header (R-14) overrides the default sort within groups; "Sort: priority" restores it. Per-repo or per-group weights only when a real case needs them.

### Filters vs. groups (D-04, proposal: (b) show greyed)

When Show bot / human / unassigned (and later F8's column filters) hide a member of a group that still has a visible member, the member stays, greyed and without actions; the group disappears only when no member passes. H1's core filter stage marks rows `filtered` instead of dropping them (Show filters and F8's column filters alike); the grouper reads that flag. F5 and F8 don't edit the same code.

## Requirements covered

- R-04 Filters hiding part of a work group (D-04).
- R-12 Tree by work group, one level, across repos.
- R-13 Epic progress.
- R-20 Held from `ignore_labels` and open native blockers, data-driven.
- R-21 Held marker and per-reason tooltip, incl. "blocks …".
- R-22 Epic order from "blocked by"; next in epic highlighted.
- R-23 Priority order (D-12).

## Out of scope

- `status-01b:analysed-awaiting-blocker` rows ("waiting on #N", F13).
- Per-column filters (F8; uses the greyed mechanism).
- Adding or editing links (GitHub).

## Acceptance criteria

- [ ] An epic with sub-issues in two repos is one group, header first, progress correct — also when the epic itself has no status label and no assignee (context row, no hold marker for its own `Epic` label).
- [ ] A blocked-by chain without an epic is one group headed by its first unblocked issue.
- [ ] A group's key stays the same across snapshots while its membership is unchanged, also when its header changes; a closed issue still in the cache neither joins two groups nor shows as "blocks #M".
- [ ] A held row lists each reason with label colour / description or "blocked by #N (repo)", and what it blocks; no session, no bot run is proposed.
- [ ] Next-in-epic rows are highlighted, also when the issue is otherwise sleeping.
- [ ] Default order follows the priority table; table-driven tests for groups, hold reasons, next in epic and priority.
- [ ] A filter hides a member → member greyed; hides all → group gone.
- [ ] Adding `"epic": true` to another ignore label in `labels.json` makes its issues epics without code change.
- [ ] An `Overview` / `Epic` issue without sub-issues shows as an ordinary row: no group, no progress.
- [ ] One `hub_ui_integration` test: a scripted snapshot with a group renders as a two-level tree with greyed context and filtered rows and a highlighted next-in-epic row (H1 fixtures, `QAbstractItemModelTester`).

## Decisions

- D-04 (open): recommend (b), as above.
- D-12 (open): recommend global rules, as above.
- D-13, D-92: hold reasons and epics come from `labels.json` data.
- D-20 (decided): `Epic` and `Overview` both flagged; epic display only with sub-issues.

## Dependencies / references

- Read first: docs/hub/requirements.md (Blocking and priority, Main view), docs/hub/architecture.md (§3 Core model), docs/hub/mcp-workspace-improvements.md (W-1).
- Code: `workflow_utils/issue_helpers.py` (`ignore_reasons`, `has_open_blocker`, `BLOCKED_BY_DEPENDENCY`), `config/label_config.py` (G4 metadata), `config/labels.json`.
- Epic {{EPIC}}; depends on {{H1}}, {{G4}}, {{MW1}} (mcp-workspace); blocks {{F13}}.
