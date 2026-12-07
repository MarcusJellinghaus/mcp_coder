# Summary — #1584 Hub: tray icon, notifications on red rows, favourites

Epic #1561, step F11. Requirements R-100 (favourites by label, always listed) and
R-105 (tray icon + desktop notification when a row turns red / dark red).

## Goal

The hub runs minimised all day: a tray icon shows how many rows need me, a
desktop notification pops when a row turns red or dark red, and issues carrying
the `favourite` label are always listed in a "Favourites" group at the top.

## Architectural / design changes

### Label data (`mcp_coder.config`)
- `labels.json` gains a third section `hub_labels` (display markers; neither
  workflow nor ignore labels). One entry: `favourite` with `"favourite": true`.
- `label_config._validate_ignore_labels` is generalised (`kind`, `flag`
  parameters) and reused for `hub_labels`; new accessor
  `get_favourite_label_names(config)`.
- `define-labels` feeds `ignore_labels` + `hub_labels` into the existing
  create-only path (create when missing, log differences, never update). Log
  texts become neutral ("Create-only labels: …"). No net new lines in
  `define_labels.py`.

### Hub core (`mcp_coder.hub.core`, Qt-free)
- `LabelCatalogue.favourite_labels: frozenset[str]` (casefolded).
- New row selector `rows/favourites.py` (`favourites`, every scope). Membership
  is `"favourites" in row.selected_by` (`is_favourite(row)`); no `PINNED` cell.
  A row picked only by `favourites` is a context row → no next action, no
  session, no dispatch (existing `context = "active" not in selected_by`).
- `filters._passes`: favourites pass the Show filters (bot / human, unassigned).
- `groups.lift_favourites(nodes, rows)`: post-grouper step, called in
  `publish.build_snapshot` right after `grouper.group`. Moves favourite rows into
  a label-only group with sentinel key `FAVOURITES_KEY = ("", 0)`, placed first.
  A node keeps a label-only header when it keeps children; a node emptied by the
  lift is dropped; no Favourites group without a passing favourite.
- New `notify.py` (pure): `Notification(issue, level, reason)`,
  `compared_rows`, `attention_count`, `worst_level`, `diff(prev, new)`,
  `gate_open(snapshot, first_taken_at)`, `format_notification`.
  Notifications are **not** a snapshot field and do not travel through the
  engine callback.
- `HubOptions.minimized: bool = False` (per run, never persisted).
- `settings.DEFAULTS["tray"] = {"close_to_tray": True}`.

### Hub UI (`mcp_coder.hub.ui`, PySide6)
- `tree_model._sorted`: the `FAVOURITES_KEY` group stays first under any sort.
- New UI extension `favourites.py`: expands the Favourites group the first time
  it appears in a run; never again (later user collapses are respected).
- New UI extension `tray.py` (`HubTray`, child QObject of the window):
  - injection points `TRAY_CLASS` and `tray_available()` (monkeypatchable);
  - icon painted at runtime (colour = worst level, number = red + dark red
    over non-context `scope_rows`), tooltip with the full text;
  - menu: Show / Close to tray (checkable, persisted `tray.close_to_tray`) /
    Quit (`app.quit()`); tray click → `show_and_raise`;
  - close hook hides the window while close-to-tray is on;
    `app.setQuitOnLastWindowClosed(not close_to_tray)`, re-applied on toggle;
  - per delivered snapshot: update icon; start-up gate; after the gate one
    coalesced `showMessage` per publish; `messageClicked` →
    `show_and_raise` + `select_issue(first)`; one log line per notification;
  - no system tray: no icon, no close hook, notifications only in the log.
- Both extensions are registered in `extensions.UI_EXTENSIONS`
  (`main_window.py` unchanged).
- `run_hub`: with `options.minimized` and a tray the window is not shown;
  without a tray the window is shown and one line is logged.
- **No "quitting" flag**: probed — `app.quit()` asks visible windows to close,
  our close hook hides the window, no visible window is left, so the quit goes
  through and `aboutToQuit` (state save, engine stop) still runs. Tray Quit and
  Ctrl+C therefore need no extra state; step 11 tests both with the window
  visible.

### Tests
- `tests/hub/ui/conftest.py`: autouse fixture forcing `tray_available` False;
  opt-in `fake_tray` fixture (fake tray class, tray available, restores
  `quitOnLastWindowClosed`).

## Files

### Created
- `src/mcp_coder/hub/core/rows/favourites.py`
- `src/mcp_coder/hub/core/notify.py`
- `src/mcp_coder/hub/ui/favourites.py`
- `src/mcp_coder/hub/ui/tray.py`
- `tests/config/test_hub_labels.py`
- `tests/hub/core/rows/test_favourites.py`
- `tests/hub/core/test_notify.py`
- `tests/hub/ui/test_favourites.py`
- `tests/hub/ui/test_tray.py`

### Modified
- `src/mcp_coder/config/labels.json`, `label_config.py`, `labels_schema.md`
- `src/mcp_coder/cli/commands/define_labels.py`
- `src/mcp_coder/cli/interactive_parsers.py`, `src/mcp_coder/cli/commands/hub.py`
- `src/mcp_coder/hub/core/labels.py`, `rows/__init__.py`, `filters.py`,
  `groups.py`, `publish.py`, `options.py`, `settings.py`
- `src/mcp_coder/hub/ui/tree_model.py`, `extensions/__init__.py`, `app.py`
- `tests/config/test_label_config.py` (only if a message changes),
  `tests/cli/commands/test_define_labels_execute.py`,
  `tests/cli/commands/test_define_labels_format.py`,
  `tests/cli/commands/test_define_labels_ignore.py`,
  `tests/cli/commands/test_hub.py`, `tests/hub/core/rows/test_basic.py`,
  `tests/hub/core/test_labels.py`, `tests/hub/core/test_filters.py`,
  `tests/hub/core/test_groups.py`, `tests/hub/core/test_publish.py`,
  `tests/hub/ui/conftest.py`, `tests/hub/ui/test_tree_model.py`,
  `tests/hub/ui/test_app.py`
- Docs: `docs/cli-reference.md`, `docs/getting-started/label-setup.md`,
  `docs/hub/architecture.md`,
  `docs/hub/data-model.md`, `docs/hub/data-inventory/row-view.md`,
  `snapshot-footer.md`, `work-groups.md`, `status-label.md`,
  `hub-memory-and-settings.md`

## Size limits
- `define_labels.py` (~748 lines): no net new lines.
- `tests/hub/conftest.py` (~726) and `vulture_whitelist.py` (~745): do not grow;
  new fixtures go in `tests/hub/ui/conftest.py` or the new test files.

## Steps
1. Label data: `hub_labels`, validator, accessor, catalogue, schema doc.
2. `define-labels` creates hub labels (create-only).
3. Favourites selector + Show-filter exemption.
4. Favourites lift in the publish pipeline.
5. Tree sort keeps the Favourites group first.
6. Expand the Favourites group once per run (UI extension).
7. `hub/core/notify.py`.
8. `--minimized` option, parser, `execute_hub`, CLI docs.
9. Tray extension: icon, count, menu, close-to-tray.
10. Tray notifications: start-up gate, coalesced message, click target.
11. `run_hub --minimized`; Quit / Ctrl+C with the window visible.
12. Remaining hub docs.

## Checks (every step)
- `mcp__mcp-tools-py__run_format_code`, `run_pylint_check`, `run_mypy_check`.
- Fast tests: `run_pytest_check(extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration"])`.
- UI steps also: `run_pytest_check(extra_args=["-n", "auto"], markers=["hub_ui_integration"])`.
- Steps adding imports between modules: `run_lint_imports_check`, `run_tach_check`.
