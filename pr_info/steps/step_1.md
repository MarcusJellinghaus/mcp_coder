# Step 1 — Blocked by column

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`
> (issue #1819). Write the tests first, then the code, then update the docs
> listed below. Keep it minimal: no new cell, no UI change. One commit.

## WHERE

- `src/mcp_coder/hub/core/assess/hold.py` — `blocker_holds`, `BlockerHold` docstring
- `src/mcp_coder/hub/core/columns/blocked_by.py` — new
- `src/mcp_coder/hub/core/columns/__init__.py` — import and register
- Tests: `tests/hub/core/columns/test_blocked_by.py` (new),
  `tests/hub/core/assess/test_hold.py`, `tests/hub/core/columns/test_basic.py`,
  `tests/hub/core/test_column_filters.py`,
  `tests/hub/core/columns/test_filter_values.py`,
  `tests/hub/ui/test_filter_header.py`
- Docs: `docs/hub/requirements.md` (R-10), `docs/hub/data-model.md`
  (PR-rows paragraph, `hold_reasons` row), `docs/hub/data-inventory/holds.md`
  (`count-only blocker reason`, `BlockerHold(ref)` rows),
  `docs/hub/data-inventory/row-view.md` (PR rows table)

## WHAT

`hold.py`:

```python
def blocker_holds(count: int, blockers: Sequence[IssueKey]) -> list[BlockerHold]:
    # count-only case now: [BlockerHold(f"blocked by {count}", more=count)]
```

`BlockerHold` docstring: `more` is the number of open blockers a `+K more`
line or a count-only line stands for.

`columns/blocked_by.py` (module docstring: what it reads — only
`row.hold_reasons`; blank and "(Blanks)" for rows without a blocker hold,
PR rows included):

```python
def _holds(row: RowView) -> list[BlockerHold]: ...
def _text(row: RowView) -> str: ...
def _sort_key(row: RowView) -> tuple[int, tuple[IssueKey, ...]]: ...
def _filter_values(row: RowView) -> tuple[str, ...]: ...
def _tooltip(row: RowView) -> str | None: ...

BLOCKED_BY_COLUMN = ColumnSpec(
    id="blocked_by", header="Blocked by", order=42, width=110,
    default_visible=True, parts=frozenset({ISSUE}),
    text=_text, sort_key=_sort_key, background=_none,   # _none from .pr
    tooltip=_tooltip, filter_values=_filter_values,
)
```

## HOW

- Imports: `BlockerHold`, `blocker_refs` from `..assess.hold`; `ISSUE`,
  `IssueKey`, `RowView` from `..model`; `ColumnSpec` from `.base`; `_none`
  from `.pr` (as `assignees.py` does).
- `columns/__init__.py`: add `BLOCKED_BY_COLUMN` to `COLUMNS` right after
  `WORK_ORDER_COLUMN` (order 41) and before `PR_COLUMN` (order 44), keeping
  `COLUMNS` sorted by `order`.

## ALGORITHM

```
holds = [r for r in row.hold_reasons if isinstance(r, BlockerHold)]
refs  = blocker_refs(row.key, holds)                       # short refs, known blockers
text  = ", ".join([*refs, *(h.text for h in holds if h.ref is None)]) if refs
        else (f"{sum(h.more for h in holds)} open" if sum(...) else "")
sort  = (len(keys) + sum(h.more for h in holds), keys)     # keys = ref IssueKeys in order
filter = refs or (text,)          # refs | ("N open",) | ("",)
tip   = "\n".join(h.text for h in holds) or None
```

## DATA

| Row's blocker holds | text | sort key | filter values | tooltip |
|---|---|---|---|---|
| none (also label-only holds, PR rows) | `""` | `(0, ())` | `("",)` | `None` |
| `#111` (same repo), `owner/x#42` | `#111, #42 (owner/x)` | `(2, (k111, k42))` | `("#111", "#42 (owner/x)")` | `blocked by #111 (owner/repo)\nblocked by #42 (owner/x)` |
| `#111` + `+2 more` | `#111, +2 more` | `(3, (k111,))` | `("#111",)` | `blocked by #111 (owner/repo)\n+2 more` |
| count-only, 2 | `2 open` | `(2, ())` | `("2 open",)` | `blocked by 2` |

## Tests (write first)

- `test_hold.py::test_blocker_holds`: count-only case expects
  `BlockerHold("blocked by 2", more=2)`.
- `test_blocked_by.py` (build rows with `make_row(hold_reasons=...)`, holds via
  `blocker_holds`, `LabelHold`):
  - parametrized text / filter values / tooltip for the DATA table rows, plus a
    label-hold-only row (blank).
  - sort: `#12` sorts before `#111`; an unblocked row first ascending.
  - spec: id, header, order 42, width 110, visible, `parts == {ISSUE}`,
    filterable.
  - acceptance: a row blocked by `#111` and `owner/repo#42` from another repo
    shows `#111, #42 (owner/repo)`.
- `test_basic.py`: add `"blocked_by"` after `"work_order"` in
  `test_default_visible_columns_by_order` and
  `test_registry_lists_columns_by_order`.
- `test_column_filters.py::test_filterable_columns_of_registry`: add
  `"blocked_by"`.
- `tests/hub/core/columns/test_filter_values.py::test_filterable_columns`: add
  `"blocked_by"` to the expected set.
- `tests/hub/ui/test_filter_header.py::test_glyphs_are_painted_for_the_filterable_columns`
  (`hub_ui_integration`): add `"blocked_by"` to the expected glyph columns.

## Docs

- R-10: add **Blocked by** to the column list (open blockers as short refs,
  sortable and filterable; `N open` when only the count is known).
- data-model PR-rows paragraph: add Blocked by to the empty columns.
- data-model `hold_reasons` row: the count-only reason carries `more=N`; the
  Blocked by column reads the `BlockerHold`s.
- holds.md: `BlockerHold(ref)` and count-only rows name the Blocked by column
  (cell, filter, tooltip).
- row-view.md PR rows table: add Blocked by to the empty columns.
