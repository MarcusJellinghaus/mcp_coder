# Summary — #1721 hub: local favourites, Show favourites filter

Part of epic #1719. Blocks #1729 (restyles the toolbar toggles, including `Show favourites`).

## Goal

Mark issues as favourites **on this machine only** (no GitHub write), list them in the
existing **Favourites** group, add issues that aren't shown through **View → Add favourite…**,
and give the Favourites group an on/off toolbar filter **Show favourites**.

## Architectural / design changes

| Area | Today | After |
|---|---|---|
| Favourite source | label only (`favourites` selector, `ctx.labels.favourite_labels`) | label **or** a local list `favourites.local` in `hub.json` (new `local_favourites` selector) |
| `is_favourite(row)` | `"favourites" in row.selected_by` | either `favourites` or `local_favourites` in `row.selected_by` (`FAVOURITE_SELECTORS`) |
| Storage | — | `hub.json` key `favourites.local: ["owner/repo#123", …]`; validated on every read and write (`clean_local_favourites`) |
| Settings write | — | engine method `set_local_favourite(key, on) -> Future[None]` (`notify=False` + explicit publish, like `set_filters`); on `HubEngineLike` and the test `FakeEngine` |
| Clean-up | — | after each **full** publish the engine calls the pure `prune_local_favourites(stored, snapshot, registry)`; it writes only when the list changed (`notify=False`, no re-publish) |
| Show filter | favourites pass every Show toggle | new `Filters.show_favourites` (default on). On: as today. Off: rows picked **only** by favourite selectors are dropped, other favourite rows go through the Show toggles; `lift_favourites` is skipped |
| Toolbar | 3 Show toggles + 2 Launch toggles | + `ToolbarToggle("show_favourites", "Show favourites", 32, "filters.show_favourites")` |
| Row actions | — | `add_favourite` / `remove_favourite` (menu only, `run` is a no-op); one shared UI handler calls `engine.set_local_favourite` when `result.ok` |
| Title column | plain title | `★ ` prefix for a local favourite; tooltip lines `favourite on this machine` / `favourite by GitHub label` |
| Menu | `MenuEntry` without shortcut | `MenuEntry.shortcut: str \| None = None`; new **View → Add favourite…** (Ctrl+Shift+F) running global action `add_favourite_dialog`, which returns `AddFavouritePayload(repos=<shown RepoRefs>)` |
| Input parsing | — | pure `hub/core/favourite_input.py`: `parse_issue_input` + `lookup_message` |
| Dialog | — | `hub/ui/favourite_dialog.py`; looks the key up in `window.model.snapshot.issues` (no GitHub request), returns to the UI thread through its own Qt signal, then `window.select_issue(key)` |
| Favourites group expand | expands once per run | expands again whenever the group reappears (flag reset in `hub/ui/favourites.py`) |

Design rules kept:

- `settings.py` stays a leaf module; the favourite logic lives in `hub/core/rows/favourites.py`.
- Local favourites outside Active stay **context rows**: no next action, no `pr_health` / `build_refresh` polling (`_active_keys` reads `"active"` only).
- Nothing is written to GitHub.
- Pruning only touches a key whose repo is shown, has `last_fetched` and no error.

## Files

### Created

- `src/mcp_coder/hub/core/actions/favourites.py` — `ADD_FAVOURITE`, `REMOVE_FAVOURITE`, `ADD_FAVOURITE_DIALOG`, `AddFavouritePayload`
- `src/mcp_coder/hub/core/favourite_input.py` — `parse_issue_input`, `lookup_message`
- `src/mcp_coder/hub/ui/favourite_dialog.py` — `AddFavouriteDialog`, `open_add_favourite_dialog`, `set_favourite_handler`
- `tests/hub/core/actions/test_favourites.py`
- `tests/hub/core/test_favourite_input.py`
- `tests/hub/core/test_engine_local_favourites.py`
- `tests/hub/ui/test_favourite_dialog.py`

### Modified

- `src/mcp_coder/hub/core/settings.py` — `DEFAULTS` (`favourites.local`, `filters.show_favourites`)
- `src/mcp_coder/hub/core/rows/favourites.py` — key helpers, `local_favourites` selector, `is_favourite`, `prune_local_favourites`
- `src/mcp_coder/hub/core/rows/__init__.py` — register `LOCAL_FAVOURITES_SELECTOR`
- `src/mcp_coder/hub/core/columns/basic.py` — Title `★ ` marker and tooltip
- `src/mcp_coder/hub/core/engine.py` — `set_local_favourite`, prune after a full publish
- `src/mcp_coder/hub/core/filters.py` — `Filters.show_favourites`, `_passes`
- `src/mcp_coder/hub/core/publish.py` — skip `lift_favourites` when Show favourites is off
- `src/mcp_coder/hub/core/ui_registry.py` — toggle, `MenuEntry.shortcut`, menu entry
- `src/mcp_coder/hub/core/actions/__init__.py` — register the actions
- `src/mcp_coder/hub/ui/base.py` — `HubEngineLike.set_local_favourite`
- `src/mcp_coder/hub/ui/favourites.py` — re-expand when the group reappears
- `src/mcp_coder/hub/ui/window_chrome.py` — menu shortcut
- `src/mcp_coder/hub/ui/extensions/__init__.py` — `UI_ACTIONS` handlers
- `tests/hub/conftest.py` — `FakeEngine.set_local_favourite`
- `tests/hub/test_fixtures.py` — fake engine writes `favourites.local`
- Tests: `tests/hub/core/rows/test_favourites.py`, `tests/hub/core/columns/test_basic.py`, `tests/hub/core/test_filters.py`, `tests/hub/core/test_publish.py`, `tests/hub/core/test_ui_registry.py`, `tests/hub/ui/test_favourites.py`, `tests/hub/ui/test_window_chrome.py`
- Docs: `docs/hub/open-decisions.md`, `docs/hub/requirements.md`, `docs/hub/data-model.md`, `docs/hub/architecture.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`, `docs/hub/data-inventory/work-groups.md`, `docs/hub/data-inventory/row-view.md`

## Steps

1. Local favourites storage, selector and Title marker (core, pure)
2. Engine: `set_local_favourite` and pruning after a full publish
3. `Show favourites` filter, toolbar toggle, Favourites group re-expand
4. Row actions Add to / Remove from favourites
5. Input parser for Add favourite… (pure)
6. View → Add favourite… dialog and menu shortcut
7. Docs

## Test commands

Unit filter (as in `.claude/CLAUDE.md`):

```python
UNIT = ["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"]
mcp__mcp-tools-py__run_pytest_check(markers=UNIT, extra_args=["<changed test files>"])
```

Qt tests under `tests/hub/ui/` mostly carry `hub_ui_integration` (local only, no external
service): run them with `markers=["hub_ui_integration"]` and their file paths.
