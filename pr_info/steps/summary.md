# Summary — #1811 feat(hub): full PR status for every displayed PR

## Goal

Every PR the hub displays shows its full status, whatever selected the row:
context rows, All-view rows, starred-only rows and extra-label-only rows get
PR health, and the PR cell shows every signal `PrHealth` already fetches.
PR rows without an issue get a red tint for a conflict or failing CI, and a
new row action "Open CI run" opens the failing CI.

## Architectural / design changes

### 1. Which rows get PR health (key set)

- `pr_health` used to assess only `ctx.active_keys` (rows picked by the
  `active` selector). It now assesses the **displayed issue keys**: the issue
  rows of `snapshot.scope_rows` (`row.kind == "issue"`), before Show toggles
  and column filters, exactly like `_active_keys` is derived.
- **Simplification compared with the issue text (same behaviour):** the issue
  proposes a new `PollContext` field fed through `engine.py` →
  `engine_sources.py` from `engine_publish.py`. `PollContext.snapshot`
  is the same snapshot `_active_keys` is computed from (both are assigned in
  `_publish`), so the source derives the set itself with a small helper
  `displayed_issue_keys(ctx.snapshot)`. No engine file changes, no new
  `PollContext` field, `active_keys` stays unchanged (still read by
  `issue_cache` and `build_refresh`).
- Parents (epics) stay excluded (`is_assessed`). `_in_rows` keeps reading
  `run.selected`, which now holds the displayed keys, so a context row's PR
  leaves the "Pull requests without issue" group (R-43 "never in both").
- "Refresh issue" forces a PR re-check for any listed issue row (a listed row
  is always displayed).
- View switches re-publish without a poll; newly shown rows get their PR
  cell on the next `pr_health` run (accepted in the issue).

### 2. `PrHealth` carries more of what it fetches (additive, `None` defaults)

`workflows/pr_health/assess.py` gains `ci_run_url`, `alerts_skipped`,
`trusted_threads`, `trusted_changes_requested`, `trusted_comments`. The counts
use the same trust + watermark filter as `trusted_feedback`, so they add up to
the old boolean. The coordinator (`checks.py`) is unaffected.

### 3. Assessment age without breaking row equality

The source keeps a `since` time per entry (`_Entry`, `_PrEntry`) that stays
the same while the `PrHealth` value stays equal. It reaches the rows through
the existing memory channel: the memory update that sets `last_pr_number`
also sets the new `RowMemory.pr_unchanged_since`; PR rows get the same
update under their PR key (`state.merge` applies memory updates to any key,
and `pr_rows` already reads `ctx.memory`). Only cells with an open PR show
the age line (same condition as the existing `last_pr_number` update).

### 4. One flag function for issue rows and PR rows

`assess/pr_cell.py::health_flags(health)` (no `auto_merge` parameter any
more) produces the full flag set for both row kinds:
merge conflict, CI failing, CI running, CI passed, behind base, blocked,
unstable, mergeability pending, draft, code-scanning alerts, unresolved
threads, changes requested, comments, untrusted feedback, untrusted PR
author, approved. Gates: `blocked` / `unstable` only while CI is neither
running nor failing; `behind base` / `blocked` / `unstable` never on a draft
(`health.draft is True`). Counts go into `PrFlag.source`, so flag texts (and
the PR column's filter values) stay stable. `DRAFT_FLAG` moves from
`pr_rows.py` to `pr_cell.py`. The auto-merge flag is gone; `RepoRef.auto_merge`
stays (config field, out of scope).

### 5. Tooltip-only data on `PrCell`

Two new fields: `ci_run_url: str | None` (tooltip line and the "Open CI run"
target of branch-only rows) and `notes: tuple[str, ...]` (tooltip-only lines:
"alerts not checked …", "unchanged since …"). Built by one helper
`health_notes(health, since)` shared by issue rows and PR rows.

### 6. PR-row tint

`pr_rows._attention`: untrusted → dark red (unchanged); merge conflict / CI
failing → red with a PR-row reason of its own (no `LABEL_REASONS["red"]`);
behind → no tint. Drafts follow the same rule (no exception, KISS). The
problem list reuses `assess/attention.py`'s `_automated_problems`, made
public as `automated_problems`.

### 7. "Open CI run" action

A second `Action` in `actions/open_pr.py` (shares its browser helper). It
applies when the row's PR cell has the `CI failing` flag; target
`<PR url>/checks` for rows with a PR number, else `PrCell.ci_run_url`.

### 8. File size

`sources/pr_health.py` is 731 of 750 lines, so step 1 moves the pure
scheduling rules (`is_final`, `_next_due` and their constants) into
`sources/pr_health_rules.py` before anything grows.

## Files

Created:
- `src/mcp_coder/hub/core/sources/pr_health_rules.py`
- `tests/hub/core/sources/test_pr_health_rules.py` (the moved `is_final` tests)
- `pr_info/steps/summary.md`, `pr_info/steps/step_1.md` … `step_9.md`

Modified (source):
- `src/mcp_coder/hub/core/sources/pr_health.py`
- `src/mcp_coder/hub/core/actions/refresh_issue.py`
- `src/mcp_coder/workflows/pr_health/assess.py`
- `src/mcp_coder/hub/core/memory.py`
- `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/assess/attention.py`
- `src/mcp_coder/hub/core/pr_rows.py`
- `src/mcp_coder/hub/core/columns/pr.py`
- `src/mcp_coder/hub/core/actions/open_pr.py`
- `src/mcp_coder/hub/core/actions/__init__.py`

Modified (tests):
- `tests/hub/core/sources/test_pr_health.py`, `test_pr_health_open_prs.py`,
  `test_pr_health_unknown_recheck.py`, `test_pr_health_settings.py` (only the
  `PollContext` helpers, where they build one)
- `tests/hub/core/actions/test_refresh_issue.py`
- `tests/workflows/pr_health/test_assess.py`, `test_assess_full_mode.py`,
  `test_assess_review_comments.py`, `test_assess_open_pr.py`
- `tests/hub/core/assess/test_pr_cell.py`, `tests/hub/core/assess/test_attention.py`
- `tests/hub/core/test_pr_rows.py`, `tests/hub/core/test_publish_pr_rows.py`
- `tests/hub/core/columns/test_pr.py`
- `tests/hub/core/actions/test_open_pr.py`

Modified (docs):
- `docs/hub/data-inventory/pr.md`
- `docs/hub/data-inventory/hub-memory-and-settings.md`
- `docs/hub/data-model.md`
- `docs/hub/requirements.md`

## Steps

1. Move the pure scheduling rules out of `sources/pr_health.py` (refactor).
2. Assess every displayed issue row (key set, Refresh issue).
3. New `PrHealth` fields: CI run URL, alerts skipped, trusted review counts.
4. "Unchanged since" per key → `RowMemory.pr_unchanged_since`.
5. `health_flags`: full flag set, draft, split review feedback, no auto-merge.
6. `PrCell.ci_run_url` / `notes` and the PR column tooltip.
7. Red tint for PR rows without an issue.
8. "Open CI run" row action.
9. Docs.
