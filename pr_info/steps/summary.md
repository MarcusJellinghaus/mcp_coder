# Summary — Hub: Excel-like filter per column header (#1580, epic #1561 step F8)

## Goal

Each categorical column header (Repo, Status, PR, Jenkins) gets a filter icon. A click on
the icon opens an Excel-like popup (search, tri-state "(Select all)", one checkbox per
distinct value with its count, OK / Cancel / Clear). Filtered rows are hidden (D-04),
filters persist in `hub.json` under `column_filters`, the footer shows "N filters active",
and View → "Clear all filters" resets them. Requirements: R-108, R-14 (column part).

## Architectural / design changes

### Core (`hub/core/`, Qt-free)

- **One concept: "filterable columns".** `ColumnSpec` gets an optional
  `filter_values: Callable[[RowView], Sequence[str]] | None = None`.
  `filterable_columns(columns) -> {column_id: filter_values}` (in `filters.py`) is the only
  definition of "registered filterable column". Publish, the snapshot field, the engine merge
  and the UI header all use it. A stored key outside that set is *dormant*: ignored by the
  filter stage, kept on save.
- **Values.** `""` is the no-value sentinel everywhere (shown as "(Blanks)").
  - Repo, Status: the cell text (`spec.text(row)`).
  - Jenkins: `JenkinsCell.status`, plus `"waiting"` when `cell.waiting`; `""` without a build.
    (Implemented as the issue states: a waiting build carries both `running` and `waiting`.)
  - PR: the `PrFlag.text` of each flag; no PR / no flags → `""`.
  - Issue, Title, Next Action: none.
- **Plain data, no new types.** Column filters are `Mapping[str, tuple[str, ...]]` of
  *excluded* values (new values show by default). Four small functions in `filters.py`:
  `row_passes`, `distinct_values`, `clean_column_filters` (validation of hand-edited
  `hub.json`), `merge_column_filters` (dormant-preserving merge).
- **Filter stage.** `apply_filters(rows, filters, *, column_filters=None, columns=None)`;
  the column check is its own predicate (no favourites exception — `_passes` keeps the
  favourites exemption for the Show toggles only). Empty mapping → stage skipped. Excluded
  lists become `frozenset`s once per publish.
- **Publish.** `Registries.columns` (default `()`). `build_snapshot` cleans
  `settings.get("column_filters", {})`, keeps registered filterable ids, passes them to
  `apply_filters` and stores them in the new `HubSnapshot.column_filters` (default empty).
  The grouper and `lift_favourites` run on the filtered rows, so a filtered member / favourite
  disappears from its group.
- **Engine.** `engine.set_column_filters(mapping)`: `SettingsStore.update("column_filters",
  merge, notify=False)` then a publish (no poll) — like `set_filters`. The mapping is the
  full set of filters for the registered columns; ids outside them are ignored, dormant keys
  kept. `{}` = Clear all. The engine's `Registries(...)` passes `columns=self._columns`.
  `HubEngineLike` (and the test `FakeEngine`) gain `set_column_filters`.
- **Footer.** New segment `filters_active` (order 60) in a new module `footer/filters.py`;
  reads only `snapshot.column_filters`; text "N filters active", tooltip lists column ids.

### UI (`hub/ui/`)

- **`filter_popup.py`**: `FilterPopup(QFrame)` with `Qt.Popup`, built from stock widgets
  (`QLineEdit`, tri-state `QCheckBox`, `QListWidget` with checkable items,
  `QDialogButtonBox` OK / Cancel + "Clear"). `show_filter_popup(window, engine, spec, pos)`
  computes `distinct_values` over `window.model.snapshot.scope_rows` on open and calls
  `engine.set_column_filters` with the full mapping (current `snapshot.column_filters` with
  this column replaced / removed).
- **`filter_header.py`**: one object, `FilterHeaderStyle(QProxyStyle)`, both paints and
  hit-tests. `drawControl(CE_HeaderLabel)` shrinks the label rect, paints a `▾` glyph in the
  freed right edge (bold + coloured when filtered) and records that rect per section;
  `eventFilter` on `header.viewport()` consumes left press + release on a recorded rect and
  opens the popup. Right clicks and label clicks pass through (column chooser, sorting
  unchanged). No `setHeader`, no header subclass. `install(...)` wires it, repaints on
  `bridge.snapshot_ready` (highlight from that signal's snapshot) and adds View →
  "Clear all filters". Registered as one `UiExtension` in `UI_EXTENSIONS`.
  `main_window.py` is not touched.

## Files

### Created

| File | Content |
|---|---|
| `src/mcp_coder/hub/core/footer/filters.py` | `render_filters_active`, `FILTERS_ACTIVE_SEGMENT` |
| `src/mcp_coder/hub/ui/filter_popup.py` | `FilterPopup`, `show_filter_popup` |
| `src/mcp_coder/hub/ui/filter_header.py` | `FilterHeaderStyle`, `install` |
| `tests/hub/core/columns/test_filter_values.py` | `filter_values` of every column |
| `tests/hub/core/test_column_filters.py` | `row_passes`, `distinct_values`, clean / merge, `apply_filters` |
| `tests/hub/core/test_publish_column_filters.py` | filter stage in `build_snapshot` |
| `tests/hub/core/test_engine_column_filters.py` | `set_column_filters` path, persistence, dormant keys |
| `tests/hub/core/footer/test_filters.py` | `filters_active` segment |
| `tests/hub/ui/test_filter_popup.py` | popup behaviour (hub_ui_integration) |
| `tests/hub/ui/test_filter_header.py` | header icon, clicks, highlight, menu, state restore, real-engine flow (hub_ui_integration) |

### Modified

| File | Change |
|---|---|
| `src/mcp_coder/hub/core/columns/base.py` | `ColumnSpec.filter_values` |
| `src/mcp_coder/hub/core/columns/basic.py` | `filter_values` on `REPO_COLUMN`, `STATUS_COLUMN` |
| `src/mcp_coder/hub/core/columns/jenkins.py` | `jenkins_filter_values`, set on `JENKINS_COLUMN` |
| `src/mcp_coder/hub/core/columns/pr.py` | `_filter_values`, set on `PR_COLUMN` |
| `src/mcp_coder/hub/core/filters.py` | new functions; `apply_filters` keywords |
| `src/mcp_coder/hub/core/model.py` | `HubSnapshot.column_filters` |
| `src/mcp_coder/hub/core/publish.py` | `Registries.columns`; column-filter stage |
| `src/mcp_coder/hub/core/engine.py` | `set_column_filters`; `columns=self._columns` in `Registries(...)` |
| `src/mcp_coder/hub/core/footer/__init__.py` | register `FILTERS_ACTIVE_SEGMENT` |
| `src/mcp_coder/hub/ui/base.py` | `HubEngineLike.set_column_filters` |
| `src/mcp_coder/hub/ui/extensions/__init__.py` | `UiExtension("column_filters", filter_header.install)` |
| `vulture_whitelist.py` | `_.drawControl` on the existing Qt-override line |
| `tests/hub/conftest.py` | `FakeEngine.set_column_filters` (+ `column_filters_set`) |
| `tests/hub/core/footer/test_basic.py` | `test_segments_registered_in_order` |
| `tests/hub/ui/test_scale.py` | `_registries` passes `columns=COLUMNS`; new column-filter scale test |
| `docs/hub/architecture.md` | §3 column-spec row (`filter_values`), ui_registry line drops "(F8)", testing bullet |
| `docs/hub/data-model.md` | §4.11: `column_filters` row; `rows` row names `row_passes` |
| `docs/hub/data-inventory/snapshot-footer.md` | `filters_active` row |

No other existing file is edited (in particular not `main_window.py`, `tests/hub/core/test_filters.py`,
`tests/hub/ui/conftest.py`).

## Steps (one commit each)

1. `ColumnSpec.filter_values` and the four columns' values.
2. `filters.py`: `row_passes`, `distinct_values`, clean / merge, `apply_filters` keywords.
3. Publish: `Registries.columns`, `HubSnapshot.column_filters`, filter stage, scale test.
4. Engine: `set_column_filters`, `HubEngineLike`, `FakeEngine`.
5. Footer: `filters_active` segment.
6. UI: filter popup.
7. UI: header decoration, View menu entry, extension registration, real-engine flow test.

## Checks for every step

`mcp__mcp-tools-py__run_format_code`, `run_pylint_check`, `run_mypy_check`,
`run_pytest_check` (fast unit set with `-n auto`, see `.claude/CLAUDE.md`; plus
`markers=["hub_ui_integration"]` for steps 3, 6, 7). All must pass before the commit.
