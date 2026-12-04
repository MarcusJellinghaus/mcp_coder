<!--
title: Hub: row context menu, double-click actions and quick refresh
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement]
step: F7
depends_on: [H1, MW1]
blocks: [F9]
-->

**Blocked by** {{H1}}, {{MW1}} (mcp-workspace). Part of epic {{EPIC}} (step F7).

## Purpose

Opening an issue or getting its current status means leaving the hub or waiting for the next poll. After this issue every row has a context menu with the actions that apply to it, double-click does the obvious thing per cell, and double-clicking the Status cell re-reads that one issue from GitHub within a second or two.

## Scope

### Context menu — `hub/ui/context_menu.py`

- Built from H1's action registry: every registered action whose "applies to this row" check is true, in registry order; nothing greyed (clutter-free). Runs the action through the engine (worker thread, future); result or error goes to the status bar and the log.
- Entries other steps register by themselves: `open_console` (F2), `open_pr` (F3), open session (F1), merge (F9), history (F10). F7 adds no code for them.

### Actions — `hub/core/actions/`

- `open_issue.py`: opens the issue's `url` from `IssueData` in the browser (`webbrowser.open`); always applies.
- `refresh_issue.py`: quick refresh of one issue (R-71) with MW1's `refresh_issue_in_cache(repo_identifier, issue_manager, number) -> IssueData` (one GET, written into the shared cache incl. MW1 link fields). The returned issue replaces the row's issue facts; the row is re-assessed and a new snapshot published.
  - One pending refresh per issue; a second request while pending is ignored.
  - While pending the Status cell shows a busy marker; on error the old value stays, the cell tooltip shows the error, one WARNING line.
  - `GitHubRateLimitError` → no retry, footer / log say until when.
  - Applies to every row of a configured repo.

### Double-click — `hub/ui`

H1's column specs carry a double-click action id; the view runs it through the registry when it applies.

| Cell | Action | Owner |
|---|---|---|
| Issue | `open_issue` | F7 |
| Status | `refresh_issue` | F7 |
| Jenkins | `open_console` | F2 |
| PR | `open_pr` | F3 |
| other | none | — |

F7 sets the ids on H1's Issue and Status column specs (one line each) and adds the view handler if H1 has none.

### Build-finished refresh

F2 refreshes an issue when its build finishes, through an incremental cache read until this lands. If F2 is merged, switch its trigger to `refresh_issue` (one call); otherwise F2 picks it up.

## Requirements covered

- R-50 Context menu per row with every action that applies.
- R-51 Double-click: issue → GitHub, Status → quick refresh, Jenkins → console, PR → PR.
- R-71 Quick refresh of one issue on double-click of its Status cell (and the build-finished trigger).

## Out of scope

- The console and PR actions themselves (F2, F3); merge (F9); history view (F10); open session (F1).
- Full and incremental refresh of all issues (H1).

## Acceptance criteria

- [ ] Right-click on a row shows only the actions that apply; with only H1 + F7 merged: open issue, refresh.
- [ ] A newly registered action appears in the menu without UI changes (test with a dummy action).
- [ ] Double-click on Issue opens the issue; on Status refreshes it; on Jenkins / PR runs the owning step's action when registered, else nothing.
- [ ] Quick refresh makes exactly one GitHub call, updates the cache file and the row, and never blocks the UI thread.
- [ ] Repeated double-clicks during a pending refresh start no second call.
- [ ] A failed refresh keeps the old row, shows the error in the tooltip, logs one WARNING.
- [ ] `hub.core` action tests run without a display.

## Decisions

- No open decision. Console and PR double-click belong to F2 / F3 (R-30, R-40); F7 wires the mechanism and the Issue and Status cells.

## Dependencies / references

- Read first: docs/hub/requirements.md (Actions, Refresh), docs/hub/architecture.md (§3 Extension points, §4 Threads), docs/hub/mcp-workspace-improvements.md (W-3).
- Code: `mcp_workspace_github.py` shim (export `refresh_issue_in_cache` there once MW1 is released), `icoder/ui/app.py` (`on_branch_info_bar_refresh_issue` / `_refresh_issue_work`) with `icoder/services/branch_info_service.py` (`begin_issue_fetch` / `end_issue_fetch`): the existing one-pending-refresh-on-a-worker pattern.
- Epic {{EPIC}}; depends on {{H1}}, {{MW1}} (mcp-workspace); blocks {{F9}}.
