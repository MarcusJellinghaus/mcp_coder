# Issue #1809 — hub window chrome: Merge in the right-click menu only, File → Exit, app identity, toolbar spacing, bigger refresh

Part of epic #1768. Builds on #1805 (status-10 `ready to merge`, PR #1817) and #1806 (`MERGE_PR`, `PRs:` combo, start-up summary, PR #1816).

## Goal

- Merge is offered only in the row's right-click menu; no push button is painted in the Next Action cell. The Next Action text `ready to merge` carries the signal, now also for `merge_failed` (status-99f) rows whose PR is merge-ready.
- File is the first menu: File → Exit (`Ctrl+Q`) quits the hub even with close-to-tray on; the tray's Close to tray action is also in File.
- The toolbar groups get visible space between them; the ⟳ refresh button is 1.5× the application font.
- Windows shows "mcp-coder hub" instead of "Python" (application name, window icon, AppUserModelID + registry display name); the start-up notification has the title "mcp-coder hub" and the summary in its body.

## Architectural / design changes

1. **Inline-action concept removed.** Until now an `Action` could be `inline=True`; publish asked every row's inline candidates `applies` (`make_finisher(columns, actions, provisional)`), stored the winning id in `RowView.inline_action`, the tree model resolved it through `INLINE_ACTION_ROLE` and `CellDelegate` painted and hit-tested a push button (`button_rect`, `editorEvent`, `inline_clicked` → `WindowActions._on_inline`). The whole path goes:
   - `Action.inline`, `actions.base.inline_action()`;
   - `make_finisher(columns)` (no `actions` / `snapshot`), `Registries.actions`, the `provisional` snapshot in `build_snapshot` (a small publish speed-up: no per-row `applies` calls);
   - `RowView.inline_action` (it took part in row equality, so it is removed everywhere in one step);
   - `HubTreeModel(columns, parent=None)` (no `actions`), `INLINE_ACTION_ROLE`;
   - `CellDelegate.button_rect` / `editorEvent` / `inline_clicked`, `WindowActions._on_inline`.
   Row actions now have exactly one UI path: the context menu (`row_menu` / `_trigger`), plus `double_click` / links. The engine keeps `actions` for its action runner.
2. **`ready to merge` is a shared constant** (`READY_TO_MERGE` in `hub/core/assess/next_action.py`) used by the status-10 branch and a new status-99f branch `_merge_failed_action`, placed right after the status-10 branch in `_action` (after `held`; a live session text still wins; before the launch / assignment texts).
3. **File menu** is created by `WindowChrome._build_file_menu()` before `_build_menus()`, so `menu()` (creation order) makes it the first menu. The tray extension appends its existing `close_to_tray_action` to `window.menu("File")` — one `QAction` in two menus, so both stay in sync without extra code. No tray → no File → Close to tray.
4. **Toolbar styling stays in `apply_chrome`** (`hub/ui/chrome.py`): a `QToolBar::separator` rule (1 px line colour, 10 px margins) styles every toolbar separator, and a `QToolButton#refresh_button` font-size rule sets 1.5× the application font. `apply_chrome` re-runs only on palette change; the rule does not depend on the zoom, which only changes the tree and footer fonts.
5. **App identity** is a new small module `hub/ui/app_identity.py` (`register_windows_identity()`), called first in `run_hub` before the `QApplication` exists; it uses a positive `sys.platform == "win32"` guard plus `hasattr(ctypes, "windll")` (as `utils/tui_preparation.py`). `run_hub` then sets `setApplicationName(APP_NAME)` and `setWindowIcon(paint_icon(Attention.NONE, 0))`. Tests patch `register_windows_identity` so no test writes HKCU or changes the test process's AppUserModelID.

## Files

Created:
- `src/mcp_coder/hub/ui/app_identity.py`
- `tests/hub/ui/test_app_identity.py`

Modified (source):
- `src/mcp_coder/hub/core/assess/next_action.py`
- `src/mcp_coder/hub/core/actions/base.py`
- `src/mcp_coder/hub/core/actions/merge.py`
- `src/mcp_coder/hub/core/render.py`
- `src/mcp_coder/hub/core/publish.py`
- `src/mcp_coder/hub/core/engine.py`
- `src/mcp_coder/hub/core/model.py`
- `src/mcp_coder/hub/core/assess/base.py`
- `src/mcp_coder/hub/core/pr_rows.py`
- `src/mcp_coder/hub/ui/tree_model.py`
- `src/mcp_coder/hub/ui/delegate.py`
- `src/mcp_coder/hub/ui/main_window.py`
- `src/mcp_coder/hub/ui/window_actions.py`
- `src/mcp_coder/hub/ui/window_chrome.py`
- `src/mcp_coder/hub/ui/chrome.py`
- `src/mcp_coder/hub/ui/tray.py`
- `src/mcp_coder/hub/ui/app.py`
- `vulture_whitelist.py`

Modified (tests):
- `tests/hub/builders.py`
- `tests/hub/test_real_data_probe.py`
- `tests/hub/core/assess/next_action_rows.py`, `tests/hub/core/assess/test_next_action_status.py`, `tests/hub/core/assess/test_base.py`
- `tests/hub/core/actions/test_base.py`, `test_merge.py`, `test_merge_pr.py`, `test_assign.py`, `test_dependabot.py`, `test_favourites.py`, `test_issue_history.py`, `test_open_pr.py`
- `tests/hub/core/test_render.py`, `test_publish.py`, `test_publish_footer_only.py`, `test_pr_rows.py`
- `tests/hub/ui/test_delegate.py`, `test_merge_ui.py`, `test_window_actions.py`, `test_work_groups.py`, `test_scale.py`, `test_window_chrome.py`, `test_chrome.py`, `test_tray.py`, `test_app.py`

Modified (docs):
- `docs/hub/requirements.md`, `docs/hub/open-decisions.md`, `docs/hub/data-model.md`, `docs/hub/architecture.md`
- `docs/hub/data-inventory/pr.md`, `docs/hub/data-inventory/row-view.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`

## Steps

1. `ready to merge` constant and the status-99f Next Action.
2. Remove the inline-button path (core + UI + docs in one commit).
3. File menu: Exit (`Ctrl+Q`) and the tray's Close to tray.
4. Toolbar: separator rule and 1.5× refresh button.
5. App identity: application name, window icon, Windows AppUserModelID + registry display name.
6. Start-up notification: title `NOTIFY_TITLE`, summary in the body.
