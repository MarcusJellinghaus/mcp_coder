# Summary — #1813 feat(hub): also show issues by label

View → **Also show labels…** lets the user pick labels (e.g. `bug`). Every open
cached issue with a chosen label becomes a row. An issue no other selector lists
goes into a **Label: <name>** group right after Favourites; an issue already
listed stays in its normal group. A hidden-by-default **Labels** column shows
an issue's non-status labels and filters like the other columns.

## Architectural / design changes

All changes plug into existing extension points; no new mechanism is added.

| Extension point | Change |
|-----------------|--------|
| Settings (`hub/core/settings.py`) | New `DEFAULTS["view"] = {"extra_labels": []}`. Read through `clean_extra_labels` (strings only, casefolded dedupe, order kept) because `hub.json` is hand-editable. |
| Row selectors (`hub/core/rows/`) | New `extra_labels` selector (order 320, every scope): open cached issues carrying any chosen label (casefolded). Picks every match so "listed because" (`selected_by`) stays complete. Nothing is fetched. |
| Row contributors (`hub/core/assess/status.py`) | New `LABELS` cell: the issue's non-`status-*` labels in issue order, set by `StatusContributor` next to `ASSIGNEES`. One cell feeds both the grouping and the column. |
| Columns (`hub/core/columns/`) | New `labels` column (hidden by default, modelled on `assignees.py`); filter values = the `LABELS` cell or `("",)`; blank on PR rows (they have no `LABELS` cell). |
| Grouping (`hub/core/groups.py`, `publish.py`) | New `lift_label_groups(nodes, rows, labels, favourites_lifted)` runs after `lift_favourites`. Rows with `selected_by == ("extra_labels",)` move; with favourites not lifted (Show favourites off) so do rows whose `selected_by` holds `extra_labels` and otherwise only favourite selectors (`FAVOURITE_SELECTORS`). They move into one label-only group per chosen label: key `(f"label:{name.casefold()}", 0)`, label `Label: <name>`, first matching label in `view.extra_labels` order wins. Groups are placed right after the Favourites group (first when there is none). The row-removal code of `lift_favourites` becomes a shared private helper `_remove_rows`. A label-only row whose `LABELS` cell holds no chosen label (e.g. a hand-edited status label) is simply not lifted. `is_pinned_group(key)` tells Favourites and label groups apart from work groups. |
| Engine (`hub/core/engine_commands.py`) | `set_extra_labels(labels)`: saves with `notify=False` and re-publishes, like `set_local_favourite`. Added to `HubEngineLike` and `FakeEngine`. |
| Actions (`hub/core/actions/`) | New global action `extra_labels_dialog` returning an `ExtraLabelsPayload` (checklist labels + saved choice), like `add_favourite_dialog`. Checklist = non-status labels of the snapshot's cached issues (shown repos) plus the saved list, deduped casefolded, sorted casefolded. |
| UI registry / Qt | `MENU_ENTRIES` gets View → "Also show labels…". New `hub/ui/extra_labels_dialog.py` (plain `QDialog` + checkable `QListWidget`); OK saves the ticked labels in display order. `favourite_dialog._find_window` is renamed `find_window` and reused. `hub/ui/favourites.py` expands every pinned group on appearance; `tree_model._sorted` / `_shows_relations` treat pinned groups like Favourites. |

Behaviour that follows without extra code:
- View All: `all_open` picks every open issue, so no row is picked by `extra_labels` alone → no label group.
- Label-only rows are context rows (`"active" not in selected_by`): no Next Action, not counted, dimmed like favourites.
- Show buttons and column filters run before grouping, so they apply to label-only rows as to any row.
- Show favourites off: `lift_favourites` is skipped; label groups then come first. A favourite that also carries a chosen label (`selected_by` = `extra_labels` plus favourite selectors only) passes the Show filter (`_passes` drops favourite-only rows) and goes into its "Label: X" group, never a loose node. With Show favourites on it sits in Favourites.

## Files

### Created
- `src/mcp_coder/hub/core/rows/extra_labels.py`
- `src/mcp_coder/hub/core/columns/labels.py`
- `src/mcp_coder/hub/core/actions/extra_labels.py`
- `src/mcp_coder/hub/ui/extra_labels_dialog.py`
- `tests/hub/core/rows/test_extra_labels.py`
- `tests/hub/core/columns/test_labels.py`
- `tests/hub/core/test_publish_extra_labels.py`
- `tests/hub/core/test_engine_extra_labels.py`
- `tests/hub/core/actions/test_extra_labels.py`
- `tests/hub/ui/test_extra_labels_dialog.py`

### Modified
- `src/mcp_coder/hub/core/settings.py` — `DEFAULTS["view"]`
- `src/mcp_coder/hub/core/rows/__init__.py` — register selector
- `src/mcp_coder/hub/core/assess/status.py` — `LABELS` cell
- `src/mcp_coder/hub/core/columns/__init__.py` — register column
- `src/mcp_coder/hub/core/groups.py` — `_remove_rows`, `lift_label_groups`, `is_pinned_group`
- `src/mcp_coder/hub/core/publish.py` — call the label lift
- `src/mcp_coder/hub/core/engine_commands.py` — `set_extra_labels`
- `src/mcp_coder/hub/core/actions/__init__.py` — register action
- `src/mcp_coder/hub/core/ui_registry.py` — menu entry
- `src/mcp_coder/hub/ui/base.py` — `HubEngineLike.set_extra_labels`
- `src/mcp_coder/hub/ui/favourite_dialog.py` — `_find_window` → `find_window`
- `src/mcp_coder/hub/ui/extensions/__init__.py` — `UI_ACTIONS` entry
- `src/mcp_coder/hub/ui/favourites.py` — expand every pinned group
- `src/mcp_coder/hub/ui/tree_model.py` — pinned groups in `_sorted` / `_shows_relations`
- `tests/hub/fakes.py` — `FakeEngine.set_extra_labels`
- `tests/hub/core/test_settings.py`, `tests/hub/core/rows/test_basic.py`, `tests/hub/core/assess/test_status.py`, `tests/hub/core/columns/test_basic.py`, `tests/hub/core/test_column_filters.py`, `tests/hub/core/test_groups.py`, `tests/hub/core/test_ui_registry.py`, `tests/hub/test_fixtures.py`, `tests/hub/ui/test_favourites.py`, `tests/hub/ui/test_tree_model.py`
- Docs: `docs/hub/requirements.md`, `docs/hub/data-model.md`, `docs/hub/architecture.md`, `docs/hub/data-inventory/row-view.md`, `docs/hub/data-inventory/work-groups.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`

## Steps

1. Setting + `extra_labels` selector
2. `LABELS` cell + Labels column
3. Label groups (lift + publish)
4. Engine setter `set_extra_labels`
5. `extra_labels_dialog` action + payload
6. Qt dialog + View menu entry
7. Pinned label groups in the tree (sort, relations, auto-expand)
8. Docs
