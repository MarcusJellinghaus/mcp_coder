# Summary — #1577 Hub: double-click actions, open issue and quick refresh

Part of epic #1561 (step F7). Blockers H1a, H1b, MW1, MW2 and the sibling F3 (`open_pr`) are merged.

## Goal

- Every hub row offers **Open issue** and **Refresh issue** in its context menu.
- Double-click on the **Issue** cell opens the issue in the browser (R-51).
- Double-click on the **Status** cell re-reads that one issue from GitHub (R-71).

## Architectural / design changes

F7 plugs into extension points that already exist. It adds no new mechanism.

| Extension point (owner) | F7 use |
|---|---|
| `ACTIONS` list, `hub/core/actions/__init__.py` (H1a) | two new `scope="row"` actions appended after `OPEN_PR`; the menu order is the list position |
| `ColumnSpec.double_click`, `hub/core/columns/base.py` (H1a) | set on `ISSUE_COLUMN` / `STATUS_COLUMN`, ids taken from the action constants |
| `HubEngine.run_action` / `_run_action` (H1a) | unchanged: busy slot, rejection of a second action, exception → one WARNING + `_action_error` message |
| `ActionResult` channels `issues`, `memory`, `removed_issues` (H1a) | carry the refreshed `IssueData`, `RowMemory.refreshed_at`, or the removal of a deleted / transferred issue |
| Context menu, double-click dispatch, status-bar message (H1b) | unchanged; `hub/ui` is not touched |
| Shim `mcp_coder.mcp_workspace_github` | re-exports MW1's `refresh_issue_in_cache` |

Design rules:

- **The actions stay thin.** `open_issue` calls `webbrowser.open(row.url)`. `refresh_issue` makes one `refresh_issue_in_cache` call and maps its return value onto `ActionResult`. Neither has retry, pause, pending set or error handling; exceptions propagate to the engine.
- **Same cache file as the poll:** `RepoIdentifier.from_full_name(ref.full_name)` (never `from_repo_url`).
- **Timezone-aware `read_at`:** `utc_now()` from `hub/core/rate_budget.py`, taken *before* the call.
- **The memory update preserves the row's state:** `lambda m: dataclasses.replace(m, refreshed_at=read_at)`. Never build a fresh `RowMemory`.
- **Guards inside `run`, not `applies`:** both `applies` return `True`. In `run`, `row is None` or an unconfigured repo gives `ok=False`.
- **`hub.core` stays UI-free and display-free:** all core tests run without Qt. One `hub_ui_integration` test covers the double-clicks.

## Files

Created:

- `src/mcp_coder/hub/core/actions/open_issue.py` — `OPEN_ISSUE`
- `src/mcp_coder/hub/core/actions/refresh_issue.py` — `REFRESH_ISSUE`
- `tests/hub/core/actions/test_open_issue.py`
- `tests/hub/core/actions/test_refresh_issue.py`

Modified:

- `src/mcp_coder/mcp_workspace_github.py` — export `refresh_issue_in_cache`
- `src/mcp_coder/hub/core/actions/__init__.py` — append both actions to `ACTIONS`
- `src/mcp_coder/hub/core/columns/basic.py` — `double_click` ids on Issue / Status
- `src/mcp_coder/hub/core/sources/issue_cache.py` — module docstring (no longer the only cache writer)
- `tests/hub/core/columns/test_basic.py` — double-click id assertions
- `tests/hub/ui/test_window_actions.py` — one double-click test with the real `ACTIONS`
- `docs/hub/mcp-workspace-improvements.md` — W-3 wording
- `docs/hub/data-model.md` — §4.2 "planned: MW1" removed
- `docs/hub/data-inventory/hub-memory-and-settings.md` — `RowMemory.refreshed_at` row

## Steps (one commit each)

1. `open_issue` action, registered — `step_1.md`
2. Shim export and `refresh_issue` action, registered; unit, engine and row-menu tests — `step_2.md`
3. Double-click ids on the Issue and Status columns — `step_3.md`
4. `hub_ui_integration` double-click test — `step_4.md`
5. Docs drift and the `issue_cache.py` docstring — `step_5.md`

## Checks for every step

```
mcp__mcp-tools-py__run_format_code
mcp__mcp-tools-py__run_pylint_check
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_lint_imports_check
mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration"])
```

Step 4 also runs `markers=["hub_ui_integration"]`.
