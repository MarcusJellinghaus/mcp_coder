# Summary — #1808 feat(hub): legend with colour swatches, "!" attention marker + Details…, clearer Show buttons

Part of epic #1768. One PR, six steps, one commit per step.

## Goal

- **Legend:** Help → Legend shows real colour swatches (attention levels, grey text, Jenkins
  cells) with examples, as HTML in a `QTextBrowser`, theme-aware.
- **"!" marker:** every row at yellow or above shows a level-coloured "!" in its Next Action
  cell. Hovering the "!" shows only the level name and the reasons. Group headers with a red
  child get one "!". A right-click **Details…** entry shows `row_details_text(row)` with Copy.
- **Show buttons:** Bot / Human / Unassigned get tooltips, ✓/✗ in their text, and a neutral
  checked fill instead of the selection blue. The footer shows "N rows hidden by Show".

## Architectural / design changes

### Core (Qt-free)

| Change | Where | Why |
|---|---|---|
| `count_hidden_by_show(rows, filters) -> int` | `hub/core/filters.py` | The one helper behind "hidden by Show" (Decision 15). Publish and diagnostics' `_hidden_rows` both use it. |
| `HubSnapshot.hidden_by_show: int = 0` | `hub/core/model.py` | Footer segments see only the snapshot, and the Show state lives in settings (Decision 7). Set in `build_snapshot` from `scope_rows`, so column filters do not affect it. `footer_snapshot` keeps `prev`'s value through `dataclasses.replace`. |
| `hidden_by_show` footer segment (right zone, order 61) | `hub/core/footer/filters.py`, registered in `footer/__init__.py` | "N rows hidden by Show"; hidden when N is 0. |
| Show-button tooltips, ✓/✗ in `toggle_text` for `kind="filter"`, updated `ToggleKind` doc | `hub/core/ui_registry.py` | The text shows the state, as it does for the ON/OFF switches. `PINNED_GROUP_TOGGLE` doesn't use `toggle_text`, so View → Pinned & starred group is unchanged. |
| `ATTENTION_MARKER = "!"` | `hub/core/notify.py` | The glyph is a plain string constant in core (Decision 18). |
| `attention_lines_text(node) -> str \| None` split off `header_tooltip` | `hub/core/groups.py` | Red-row list text with the `ATTENTION_LINES_MAX` cap, reused by the group "!" tooltip (Decision 14). `header_tooltip` output is unchanged. |

### UI (Qt)

| Change | Where | Why |
|---|---|---|
| `AttentionLevel(name, tint, marker, dark_marker)` + `ATTENTION_LEVELS` | `hub/ui/tree_model.py` | The one shared level table. It feeds the legend swatches and the "!" heading and colour (Decision 11). `ATTENTION_COLOURS` keeps its name and type, now derived from the table, so footer, tray and ~25 test uses stay untouched. |
| `NEXT_ACTION_HEADER_TIP` replaces `ATTENTION_LEGEND` | `hub/ui/tree_model.py` | `ATTENTION_LEGEND` is split: a one-line header tooltip here, and the Help text in `legend_html`. |
| New module: `legend_html(dark) -> str` + `show_legend_dialog(parent)` | `hub/ui/legend.py` | Pure HTML builder like `history_html`, plus a small non-modal `QDialog` with a `QTextBrowser`. `WindowChrome.show_legend` calls it; no `QMessageBox`. |
| Neutral checked fill: palette `Mid` / `ButtonText` | `hub/ui/chrome.py` `toggle_colours` | Checked no longer looks like a selected tree row. Same 4-tuple, same stylesheet. |
| Details… row-menu entry | `hub/ui/window_actions.py` `row_menu` | UI-only, not a core Action (Decision 10). Always the last entry, after a separator when core actions precede it. `row_menu` returns `None` only for label-only headers and invalid indexes. |
| `MARKER_ROLE` (`UserRole + 5`) → `tuple[Attention, str] \| None` | `hub/ui/tree_model.py` | Answered for the Next Action column only. Rows and issue-headed headers are answered in `data()`, where both `row` and `node` are in scope. Label-only headers are answered in `_label_data`. Added to `_SERVED_ROLES`. No new `GroupNode` fields: everything comes from `row`, `node.attention` and `node.attention_lines`, which `_node_changed` already compares. |
| `_view_option` (shared with `link_rect`), `_marker_rect(index)`, `_marker_colour`, `_marker_drawer`, `helpEvent` | `hub/ui/delegate.py` | The "!" is read at the start of `paint`. A cell with a marker goes through `_paint_cell` with a drawer that draws the "!", then the elided text offset after it, on the inline-button path as well. `helpEvent` shows the marker text via `QToolTip.showText(..., rect)` only inside the marker rect; the rest of the cell keeps its `ToolTipRole` tooltip. |

### "!" rules

| Node | Shown when | Level / colour | Tooltip |
|---|---|---|---|
| Any row (child, standalone, context) | `row.attention >= YELLOW` | `row.attention` | `<level name>` line, then `row.attention_reasons` |
| Issue-headed header | own level ≥ yellow, or `node.attention_lines` non-empty | max(own level, `node.attention` when it has lines) | `<level name>`, own reasons, then `attention_lines_text(node)` |
| Label-only header (incl. Pinned & starred, PR group) | `node.attention_lines` non-empty | `node.attention` | exactly `attention_lines_text(node)` |

The glyph is bold. Its colour is `ATTENTION_LEVELS[level].marker` (light palette) or `.dark_marker`
(dark palette); on a selected row it is the palette's `HighlightedText`.

### Out of scope / unchanged

- `LABEL_REASONS`, the reason texts, `(d/t)` epic progress, the Next Action and Status cell
  tooltips, View → Pinned & starred group.
- `row_details_text` is imported only from `hub/ui`, never from core: importing it from core
  would close an import cycle.

## Files

### Created

- `src/mcp_coder/hub/ui/legend.py`
- `tests/hub/ui/test_legend.py`
- `tests/hub/ui/test_attention_marker.py`

### Modified

- `src/mcp_coder/hub/core/filters.py`
- `src/mcp_coder/hub/core/model.py`
- `src/mcp_coder/hub/core/publish.py`
- `src/mcp_coder/hub/core/diagnostics.py`
- `src/mcp_coder/hub/core/footer/filters.py`
- `src/mcp_coder/hub/core/footer/__init__.py`
- `src/mcp_coder/hub/core/ui_registry.py`
- `src/mcp_coder/hub/core/notify.py`
- `src/mcp_coder/hub/core/groups.py`
- `src/mcp_coder/hub/ui/chrome.py`
- `src/mcp_coder/hub/ui/tree_model.py`
- `src/mcp_coder/hub/ui/window_chrome.py`
- `src/mcp_coder/hub/ui/window_actions.py`
- `src/mcp_coder/hub/ui/delegate.py`
- `docs/hub/architecture.md` (`ToggleKind` `filter`: ✓ / ✗ in the text, not the pressed look)
- `docs/hub/data-model.md` (`hidden_by_show` field, footer segment list; `attention_reasons`
  also shown in the "!" hover and Details…)
- `docs/hub/data-inventory/snapshot-footer.md` (footer zones, `hidden_by_show` segment row)
- `docs/hub/data-inventory/work-groups.md` (`attention_lines` also feeds the "!" tooltip via
  `attention_lines_text`)
- `docs/hub/data-inventory/row-view.md` (`attention_reasons` also shown in the "!" hover and
  Details…)
- Tests:
  - `tests/hub/core/test_filters.py`
  - `tests/hub/core/test_publish_column_filters.py`
  - `tests/hub/core/test_diagnostics.py`
  - `tests/hub/core/footer/test_filters.py`
  - `tests/hub/core/test_ui_registry.py`
  - `tests/hub/core/test_groups.py`
  - `tests/hub/ui/test_chrome.py`
  - `tests/hub/ui/test_window_chrome.py`
  - `tests/hub/ui/test_tree_model_roles.py`
  - `tests/hub/ui/test_window_actions.py`

## Steps

1. Hidden-by-Show count: core helper, snapshot field, publish, diagnostics, footer segment, docs.
2. Show buttons: tooltips, ✓/✗ text, neutral checked fill.
3. Shared level table, `ATTENTION_MARKER` constant, legend dialog, Next Action header tooltip split.
4. Details… row-menu entry.
5. "!" marker data: `attention_lines_text`, `MARKER_ROLE`.
6. "!" painting and hover in `CellDelegate`.

## Test notes

- Every test module under `tests/hub/ui/` carries `pytestmark = pytest.mark.hub_ui_integration`
  and `pytest.importorskip("PySide6.QtWidgets")`. New UI test modules do the same.
- Builders: `tests/hub/builders.py` (`make_row`, `make_snapshot`, `DEFAULT_REPO`).
