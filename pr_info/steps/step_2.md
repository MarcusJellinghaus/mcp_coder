# Step 2 — Group headers show the attention of their rows

## LLM prompt

> Read `pr_info/steps/summary.md` (sections "Architectural / design changes" 1–2 and "Decisions") and this file (`pr_info/steps/step_2.md`). Implement this step only, test first. Run the project's checks per CLAUDE.md and make one commit for this step.

## WHERE

- `src/mcp_coder/hub/core/model.py` — `GroupNode`
- `src/mcp_coder/hub/core/notify.py` — new predicate
- `src/mcp_coder/hub/core/groups.py` — new pass + text helpers
- `src/mcp_coder/hub/core/publish.py` — call the pass
- `src/mcp_coder/hub/ui/tree_model.py` — `_label_data`, `_node_changed`
- Tests: `tests/hub/core/test_groups.py`, `tests/hub/core/test_publish_pr_rows.py` (or `test_publish_favourites.py`), `tests/hub/ui/test_tree_model_roles.py`; update any existing test asserting the old label-only header text (search `tests/hub` for `PR_GROUP_LABEL`, `"Pull requests without issue"`, `FAVOURITES_LABEL`, `DisplayRole` on label-only nodes).

## WHAT

`model.py`:
```python
@dataclass(frozen=True)
class GroupNode:
    key: GroupKey
    label: str
    row: RowView | None
    children: list[RowView]
    summary: str | None
    attention: Attention = Attention.NONE
    """Worst attention of the non-context children; NONE without children."""
    attention_lines: tuple[str, ...] = ()
    """One line per child needing attention (red / dark red, non-context), children order.
    The header's "need attention" count is ``len(attention_lines)``."""
```
(`Attention` is defined above `GroupNode` in the same module.)

`notify.py`:
```python
def needs_attention(row: RowView) -> bool:
    """Return whether a row counts for the tray and group headers: non-context, red or dark red."""
```
Use it inside `attention_count` and `diff` so the rule lives in one place (behaviour unchanged in this step).

`groups.py`:
```python
ATTENTION_LINES_MAX = 10
def with_header_attention(nodes: Sequence[GroupNode]) -> list[GroupNode]
def header_text(node: GroupNode) -> str
def header_tooltip(node: GroupNode) -> str | None
def _attention_line(row: RowView) -> str
```

`publish.build_snapshot`: after `groups = lift_favourites(...) if ... else grouped`, add `groups = with_header_attention(groups)`. Update the module docstring's stage list (`… favourites lift → header attention → footer`).

`tree_model.py`:
- `_node_changed`: also compare `attention` and `attention_lines`.
- `_label_data` (label-only nodes only; `_row_data` is unchanged):
  - DisplayRole, title column → `header_text(node)`.
  - ToolTipRole, title column → `header_tooltip(node)`.
  - BackgroundRole → `background(ATTENTION_COLOURS[node.attention], self._is_dark())` when the level has a colour, else `self._header_band()`.

## ALGORITHM

```
with_header_attention(nodes):
  for node in nodes:
    if not node.children: keep node unchanged
    counted = [c for c in node.children if not c.context]
    level = max((c.attention for c in counted), default=NONE)
    lines = tuple(_attention_line(c) for c in node.children if needs_attention(c))
    yield dataclasses.replace(node, attention=level, attention_lines=lines)

_attention_line(row): f"{repo}#{n} {title}" + (f" — {'; '.join(reasons)}" if reasons else "")
  where repo = row.key[0].split("/")[-1], n = row.key[1]
header_text(node): base = f"{label} {summary}" if summary else label
  text = f"{base} — {len(children)}"; k = len(attention_lines)
  return text + (f" · {k} need attention" if k else "")
header_tooltip(node): lines = attention_lines[:MAX] + (f"…and {k-MAX} more" if k > MAX)
  return "\n".join([summary?] + lines) or None
```

## DATA

- Nodes without children keep the defaults (`NONE`, `()`).
- Nodes headed by an issue row also get the fields (for #1808) but render as today.
- Example label-only header: `Pull requests without issue — 10 · 10 need attention`; epic: `#12 Epic title (3/5) — 4`.

## Tests (write first)

- `with_header_attention`:
  - dark-red child → node `attention == DARK_RED`, one line `repo#N title — reason`.
  - context child that is red → ignored for level and lines.
  - yellow-only children → `attention == YELLOW`, no lines.
  - header row's own attention is ignored (node with `row` set and green children → `NONE`).
  - node without children unchanged; nodes value-equal across two calls.
- `header_text`: with / without summary, with k = 0 (no `·` part) and k > 0.
- `header_tooltip`: summary first; summary alone when no lines; `None` with neither; 12 lines → 10 + `…and 2 more`.
- publish: a red PR row inside the PR group → the PR group node carries the attention; a favourite red row → the Favourites node carries it (pass runs after the lift).
- tree model: a label-only node with `attention=DARK_RED` returns the dark-red tint as BackgroundRole and `header_text` as DisplayRole; a changed `attention_lines` emits `dataChanged` for the header.
