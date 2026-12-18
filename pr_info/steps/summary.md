# Summary — #1922 hub help and view polish

Part of epic #1918. Five small, independent UI / wording changes to the hub:

1. Rename View → "Also show labels…" to **"Label groups…"** (dialog title "Label groups").
2. **Yellow wording**: the legend sentence covers every yellow source; the per-row label reason becomes "the bot is fixing it".
3. **Statuses section in Help → Legend**, generated from `labels.json`, before Symbols.
4. **Every dialog follows the hub zoom** (History, Build timeline, Legend, Label groups, text dialogs, Star an issue…, Chores).
5. **View → Columns** submenu, sharing one builder with the header right-click menu.

## Architectural / design changes

- **Statuses table is Qt-free (`hub/core/legend.py`)** — two small functions, no new data classes:
  - `statuses_in_flow_order(catalogue) -> tuple[StatusInfo, ...]` — stable sort by `flow` (file order on ties, no-`flow` labels last).
  - `actor_text(info) -> str` — "who acts" words from `StatusInfo.category` (+ ", bots follow up").
  The UI reads `StatusInfo` / `IgnoreLabel` fields directly. Row-colour names and swatches reuse the existing
  `attention.LEVELS` → `ATTENTION_LEVELS[level]` (`name`, `tint`) and `_swatch(..., dark)`; no new colour map.
- **`legend_html(dark)` keeps its signature**; it loads the catalogue itself (`load_label_catalogue()`), so a
  status added to `labels.json` shows without code changes. Section order: attention table → Statuses → Symbols (last).
- **One zoom-follow helper, `follow_zoom(widget, apply=None)` in `hub/ui/zoom.py`.** It finds the controller
  (`find_zoom_controller`), applies the current level at once and connects `ZoomController.changed` to a bound
  slot of a small `QObject` child of the widget (never a lambda: a lambda on a `WA_DeleteOnClose` dialog raised
  "Internal C++ object already deleted"). Default `apply`: `widget.setFont(zoomed_font(QApplication.font(), level))`.
  Dialogs only follow the zoom — no own Ctrl+wheel / shortcuts. `ChartDialog` and `RepoDialog` are unchanged.
- **Column chooser has one builder**, `HubMainWindow._fill_column_menu(menu)`. The header menu
  (`_header_menu()`) and View → Columns (refilled on `aboutToShow`) both use it, so they never drift apart and
  need no extra state.
- No engine, settings or data-model changes. The `extra_labels` ids, `view.extra_labels` key and
  `extra_labels_dialog` UI action keep their names; only user-visible text changes.

## Files created / modified

### Modified — source
- `src/mcp_coder/hub/core/ui_registry.py` — menu entry text "Label groups…".
- `src/mcp_coder/hub/core/actions/extra_labels.py` — `Action.label`, docstrings.
- `src/mcp_coder/hub/core/labels.py` — docstring of `non_status_labels`.
- `src/mcp_coder/hub/core/rows/extra_labels.py` — module docstring.
- `src/mcp_coder/hub/core/assess/attention.py` — `LABEL_REASONS["yellow"]`.
- `src/mcp_coder/hub/core/legend.py` — `statuses_in_flow_order`, `actor_text`, `ACTORS`.
- `src/mcp_coder/hub/ui/legend.py` — `LEVEL_SENTENCES[YELLOW]`, `STATUSES_HEADING`, `_statuses_html`, zoom.
- `src/mcp_coder/hub/ui/zoom.py` — `follow_zoom`, module docstring.
- `src/mcp_coder/hub/ui/extra_labels_dialog.py` — title, docstring, zoom.
- `src/mcp_coder/hub/ui/history_dialog.py` — zoom, `_fit_columns`.
- `src/mcp_coder/hub/ui/build_timeline_dialog.py` — zoom, `_fit_columns`.
- `src/mcp_coder/hub/ui/text_dialog.py` — zoom incl. fixed font of the edit.
- `src/mcp_coder/hub/ui/favourite_dialog.py` — zoom.
- `src/mcp_coder/hub/ui/repo_dialog.py` — zoom in `show_chores_dialog`.
- `src/mcp_coder/hub/ui/main_window.py` — `_fill_column_menu`, View → Columns.

### Modified — tests
- `tests/hub/core/test_ui_registry.py`, `tests/hub/core/actions/test_extra_labels.py`, `tests/hub/ui/test_extra_labels_dialog.py`
- `tests/hub/core/assess/test_attention.py`
- `tests/hub/core/test_legend.py`, `tests/hub/ui/test_legend.py`
- `tests/hub/ui/test_zoom.py`, `tests/hub/ui/test_text_dialog.py`
- `tests/hub/ui/test_main_window.py`

### Modified — docs
- `docs/hub/requirements.md` — R-14 (column chooser), R-45 (yellow), R-111 (Label groups).
- `docs/hub/data-model.md`, `docs/hub/architecture.md`
- `docs/hub/data-inventory/hub-memory-and-settings.md`, `docs/hub/data-inventory/work-groups.md`
- `src/mcp_coder/config/labels_schema.md` — yellow.

### Created
- None (only `pr_info/steps/*`).

## Steps

1. `step_1.md` — Rename "Also show labels…" → "Label groups…".
2. `step_2.md` — Yellow wording.
3. `step_3.md` — Statuses section in Help → Legend (core functions + HTML).
4. `step_4.md` — Dialogs follow the zoom (`follow_zoom`).
5. `step_5.md` — View → Columns submenu.

## Overlap with #1919
#1919 owns `LEVEL_EXAMPLES[YELLOW]` and the Turn entries in `core/legend.SYMBOLS`; this issue owns
`LEVEL_SENTENCES[YELLOW]`, `LABEL_REASONS` and the statuses section. Do not touch #1919's parts; whichever lands
second rebases.
