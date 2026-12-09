# Step 4 — Model `data()` as lookups, colour cache (rule U1, UI side)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`). Steps 2–3 are done (`RowView.render`, `relation_prefix`, `relation_lines`, `inline_action`, `render.cell`). Implement only this step with TDD: tests first, then code. `CellDelegate` stays unchanged. Run the checks, then commit once.

## WHERE

- Modify: `src/mcp_coder/hub/ui/tree_model.py`
- Tests: `tests/hub/ui/test_tree_model_roles.py` (add), existing UI tests must keep passing unchanged (roles return the same values)

## WHAT

```python
@functools.lru_cache(maxsize=256)
def _qcolor(hex_colour: str) -> QColor

def _shows_relations(group: _Group | None, spec: ColumnSpec) -> bool
    # child of a non-Favourites group and spec.id == "title"

class HubTreeModel:
    _band: QColor | None          # header band, refreshed in apply_snapshot
    def _header_band(self) -> QColor   # lazy: header_band(QGuiApplication.palette()) once per snapshot
    def data(self, index, role=DisplayRole) -> Any
```

Remove `_background`, `_header_background`, `_chip`, `_foreground`, `_relations`, `_shown_relations` once unused. Keep `GREY`, `ATTENTION_COLOURS`, `header_band`, `_bold` (cache the font in a module-level variable created on first use). `_sorted` uses `cell(row, spec).sort_key` (both for children and for group keys).

## HOW

- `apply_snapshot` sets `self._band = None` at its start; `_header_band()` recomputes on demand.
- `KEY_ROLE` first; then compute `spec`; return early for roles the model does not serve; one `cell(row, spec)` per call for row cells.
- Tooltips stay lazy: `spec.tooltip(row)` on `ToolTipRole` only, prefixed by `row.relation_lines` when `_shows_relations`.

## ALGORITHM

```text
data(index, role):
    resolve group/row/node as today; KEY_ROLE -> key
    header = top-level and _is_header(group); spec = columns[col]
    if header and role == Font: return bold
    if row is None: Display -> label (+summary on title); Tooltip on title -> node.summary;
                    Background on header -> band; else None
    c = cell(row, spec)
    Display:    text = c.text (+ " " + summary for a title cell of a node with summary);
                prefix row.relation_prefix + " " when _shows_relations and prefix
    Background: _qcolor(c.colour) if c.colour else ATTENTION_COLOURS.get(row.attention) or (band if header)
    Foreground: GREY if c.grey else None;  CHIP: _qcolor(c.chip) if c.chip else None;  LINK: c.link
    Tooltip:    lazy, as today;  INLINE_ACTION (next_action only): _action_by_id lookup
```

## DATA

Same role values as before this step (behaviour-preserving refactor), except that no `ColumnSpec` function other than `tooltip` runs inside `data()`.

## Tests (write first)

`tests/hub/ui/test_tree_model_roles.py`:
- A spec whose `text` / `background` / `chip` / `link` / `sort_key` count their calls: after `build`-style rows rendered with that column (`make_row(columns=[spec, ...])`), reading Display / Background / Foreground / CHIP / LINK roles calls none of them; `ToolTipRole` calls `tooltip` once.
- Display of a child Title cell in a work group carries `relation_prefix`; the same row as a Favourites child or as a header does not.
- Background: column hex beats attention tint; header without colour or tint gets the band; dimmed / stale cell has `GREY` foreground.
- Sorting by a column orders by the precomputed `sort_key`.

## Checks

Format, mypy, ruff; `markers=["hub_ui_integration"]` on `tests/hub/ui/test_tree_model.py tests/hub/ui/test_tree_model_roles.py tests/hub/ui/test_link_cells.py tests/hub/ui/test_delegate.py tests/hub/ui/test_pr_column.py tests/hub/ui/test_jenkins_column.py tests/hub/ui/test_tasks_column.py tests/hub/ui/test_work_groups.py tests/hub/ui/test_main_window.py`; full unit suite. Commit: `perf(hub/ui): serve cell roles from precomputed values (#1662)`.
