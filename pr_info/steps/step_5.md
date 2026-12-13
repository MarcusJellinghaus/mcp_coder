# Step 5 — "!" marker data: `attention_lines_text` and `MARKER_ROLE`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 5** from `pr_info/steps/step_5.md`.
> Write the tests first, then the code, and make all checks pass. One commit for this step.

## Goal

The model tells the delegate, per Next Action cell, whether to draw a "!", at which level and
with which hover text. Nothing is painted yet (Step 6).

## WHERE

- `src/mcp_coder/hub/core/groups.py` — new `attention_lines_text`; `header_tooltip` reuses it
- `src/mcp_coder/hub/ui/tree_model.py` — `MARKER_ROLE`, `_SERVED_ROLES`, `_row_marker`,
  `_label_marker`, `data()`, `_label_data`, `__all__`
- Docs (consumer columns):
  - `docs/hub/data-inventory/work-groups.md` (the `GroupNode.attention_lines` row, ~line 20):
    add the consumer: `attention_lines` also feeds the "!" tooltip on issue-headed headers
    (and label-only headers) through `attention_lines_text`.
  - `docs/hub/data-inventory/row-view.md` (the `attention_reasons` row, ~line 22) and
    `docs/hub/data-model.md` (the `attention_reasons` row, ~line 375): say it is also shown in
    the "!" hover and in Details…, not only in the tooltip.

## WHAT

```python
# groups.py
def attention_lines_text(node: GroupNode) -> str | None:
    """Return up to ``ATTENTION_LINES_MAX`` attention lines, ``…and K more`` after a capped list.

    Returns:
        The lines joined by newlines; ``None`` without lines.
    """

def header_tooltip(node: GroupNode) -> str | None:   # output unchanged
    # summary line (if any), then attention_lines_text(node) (if any)

# tree_model.py
MARKER_ROLE: int = Qt.ItemDataRole.UserRole + 5
"""Role returning ``(level, hover text)`` of the cell's "!" marker, or ``None``; Next Action cells only."""

def _row_marker(row: RowView, node: GroupNode | None) -> tuple[Attention, str] | None: ...
def _label_marker(node: GroupNode) -> tuple[Attention, str] | None: ...
```

## HOW

- Add `MARKER_ROLE` to `_SERVED_ROLES`.
- In `HubTreeModel.data()`, after `spec = self._columns[index.column()]` and before the
  `row is None` dispatch: if `role == MARKER_ROLE` and `row is not None`, return
  `_row_marker(row, node) if spec.id == _NEXT_ACTION else None`. `node` is the top-level
  `GroupNode` (or `None` for children), already in scope there. Issue-headed headers render
  through `_row_data`, which has no `node`, so the role is answered here.
- In `_label_data`: if `role == MARKER_ROLE`, return
  `_label_marker(node) if spec.id == _NEXT_ACTION else None`.
- No new `GroupNode` fields. `_node_changed` already compares `row`, `attention` and
  `attention_lines`, so a changed marker triggers `dataChanged`.
- Level names come from `ATTENTION_LEVELS[level].name` (Step 3). The heading is the level name
  only (Decision 13), and reasons are listed as they are (Decision 5).

## ALGORITHM

```
_row_marker(row, node):
    lines = node.attention_lines if node is not None and node.row is row else ()
    level = max(row.attention, node.attention) if lines else row.attention
    if level < Attention.YELLOW: return None
    parts = [ATTENTION_LEVELS[level].name, *row.attention_reasons]
    if lines: parts.append(attention_lines_text(node))
    return level, "\n".join(parts)

_label_marker(node):
    text = attention_lines_text(node)
    return (node.attention, text) if text else None
```

Context rows are included in `_row_marker` (Decision 9). The group "!" appears only with red
children, because `attention_lines` holds only non-context red / dark-red children
(`needs_attention`). That also means `node.attention >= RED` whenever `lines` is non-empty.

## DATA

- Row: `(Attention.DARK_RED, "Dark red\nuntrusted PR author @x")`.
- Issue-headed header whose row is yellow, with a red child:
  `(Attention.RED, "Red\n<own reason>\nrepo#5 Child — failed step")`. The heading names the
  final `level`, not `row.attention`.
- Label-only header: `(Attention.RED, "repo#5 Child — failed step")`, exactly the text of
  `attention_lines_text`.
- Every other column, and rows below yellow without red children: `None`.

## Tests (write first)

- `tests/hub/core/test_groups.py`:
  - `attention_lines_text` returns `None` without lines and the joined lines with them.
  - With `ATTENTION_LINES_MAX + 2` lines it ends with `"…and 2 more"`.
  - The existing `header_tooltip` tests pass unchanged.
- `tests/hub/ui/test_attention_marker.py` (new; `hub_ui_integration` marker + `importorskip`;
  build models like `tests/hub/ui/test_tree_model_roles.py`, with columns sorted by `order`):
  - A dark-red row with reason "untrusted PR author @x": Next Action →
    `(DARK_RED, "Dark red\nuntrusted PR author @x")`; Title column → `None`.
  - A plain row (`Attention.NONE`) → `None`. A yellow **context** row → a yellow marker.
  - Issue-headed header: own level yellow, one red child.
    - Level `RED`, heading "Red".
    - The text has the own reason before the child's attention line.
  - Issue-headed header: no own attention and only a yellow child → `None`.
  - Label-only header with a red child → `(node.attention, attention_lines_text(node))`.
    With only a yellow child → `None`.
  - `MARKER_ROLE` is in `_SERVED_ROLES`: `model.data(index, MARKER_ROLE)` is not short-circuited.
