<!--
title: Hub: double-click actions, open issue and quick refresh
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement]
step: F7
depends_on: [H1a, MW1]
blocks: []
-->

**Blocked by** {{H1a}}, {{MW1}} (mcp-workspace). Part of epic {{EPIC}} (step F7).

## Purpose

Opening an issue or getting its current status means leaving the hub or waiting for the next poll. After this issue double-click does the obvious thing per cell, every row offers "Open issue", and double-clicking the Status cell re-reads that one issue from GitHub within a second or two.

## Scope

The context menu itself is H1b's: it lists every registered action that applies to the row (H1a's action registry). Other steps register their actions there: `open_console` (F2), `open_pr` (F3), `open_session` / `delete_session_folder` (F1), merge (F9), history (F10). The double-click dispatch is H1b's too (it runs `ColumnSpec.double_click`). F7 adds two actions and sets the Issue and Status cells' double-click ids.

### Actions — `hub/core/actions/`

- `open_issue.py`: opens the issue's `url` from `IssueData` in the browser (`webbrowser.open`); always applies.
- `refresh_issue.py`: quick refresh of one issue (R-71) with MW1's `refresh_issue_in_cache(repo_identifier, issue_manager, number) -> IssueData` (one call of a few GETs: `get_issue` also resolves `base_branch`, plus link lists when counts are non-zero; written into the shared cache incl. MW1 link fields). The returned issue replaces the row's issue facts; the row is re-assessed and a new snapshot published.
  - One pending refresh per issue; a second request while pending is ignored.
  - While pending the Status cell shows a busy marker; on error the old value stays, the cell tooltip shows the error, one WARNING line.
  - `GitHubRateLimitError` → no retry, footer / log say until when.
  - Applies to every row of a configured repo.
- Shim: whichever of F2 / F7 merges first exports `refresh_issue_in_cache` from `mcp_workspace_github.py`.

### Double-click ids

H1a's column specs carry a double-click action id; H1b's view runs it through the registry when it applies.

| Cell | Action | Owner |
|---|---|---|
| Issue | `open_issue` | F7 |
| Status | `refresh_issue` | F7 |
| Jenkins | `open_console` | F2 |
| PR | `open_pr` | F3 |
| other | none | — |

F7 sets the ids on H1a's Issue and Status column specs (one line each); no change in `hub/ui`.

## Requirements covered

- R-51 Double-click: issue → GitHub, Status → quick refresh, Jenkins → console, PR → PR.
- R-71 Quick refresh of one issue on double-click of its Status cell (F2 covers the build-finished trigger with the same MW1 call).

## Out of scope

- The context menu (H1b); the console and PR actions themselves (F2, F3); merge (F9); history view (F10); open session (F1).
- Full and incremental refresh of all issues (H1a); build-finished refresh (F2).

## Acceptance criteria

- [ ] Right-click on a row with only H1a, H1b and F7 merged shows: open issue, refresh.
- [ ] Double-click on Issue opens the issue; on Status refreshes it; on Jenkins / PR runs the owning step's action when registered, else nothing.
- [ ] Quick refresh makes one `refresh_issue_in_cache` call, updates the cache file and the row, and never blocks the UI thread.
- [ ] Repeated double-clicks during a pending refresh start no second call.
- [ ] A failed refresh keeps the old row, shows the error in the tooltip, logs one WARNING.
- [ ] `hub.core` action tests run without a display.
- [ ] One `hub_ui_integration` test: double-click on the Issue and Status cells of a scripted snapshot runs `open_issue` / `refresh_issue` through the fake action runner (H1b fixtures).

## Decisions

- No open decision. Console and PR double-click belong to F2 / F3 (R-30, R-40); the context menu and double-click dispatch are H1b's (D-97); F7 owns the Issue and Status cells' actions.

## Dependencies / references

- Read first: docs/hub/requirements.md (Actions, Refresh), docs/hub/architecture.md (§3 Extension points, §4 Threads), docs/hub/mcp-workspace-improvements.md (W-3).
- Code: `mcp_workspace_github.py` shim, `icoder/ui/app.py` (`on_branch_info_bar_refresh_issue` / `_refresh_issue_work`) with `icoder/services/branch_info_service.py` (`begin_issue_fetch` / `end_issue_fetch`): the existing one-pending-refresh-on-a-worker pattern.
- Epic {{EPIC}}; depends on {{H1a}}, {{MW1}} (mcp-workspace); its `hub_ui_integration` test uses {{H1b}}'s fixtures.
