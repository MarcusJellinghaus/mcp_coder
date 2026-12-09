# Step 2 — Core render values (rule U1, core side)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). Implement only this step with TDD: write the tests first, then the code. The UI is not touched in this step. Run the checks, then commit once.

## WHERE

- New: `src/mcp_coder/hub/core/render.py`, `tests/hub/core/test_render.py`
- Modify: `src/mcp_coder/hub/core/model.py`, `view_modes.py`, `publish.py`, `filters.py`, `columns/base.py` (docstring only), `tests/hub/conftest.py` (`make_row`), `tests/hub/core/test_view_modes.py`, `tests/hub/core/test_publish.py`, `tests/hub/core/test_filters.py`

## WHAT

### `model.py`

```python
@dataclass(frozen=True, slots=True)
class CellRender:
    """Render-ready values of one cell, computed once per snapshot (render stage)."""
    text: str
    colour: str | None          # column's own background, "#rrggbb"; None = attention tint / none
    grey: bool                  # dimmed row, or the column reads a stale part
    sort_key: Any
    filter_values: tuple[str, ...] | None   # None: column has no filter
    link: str | None
    chip: str | None            # "#rrggbb"

class RowView:  # append after `busy`
    render: Mapping[str, CellRender] = field(default_factory=dict, compare=False)
    relation_prefix: str = field(default="", compare=False)       # e.g. "↳⇢"
    relation_lines: tuple[str, ...] = field(default=(), compare=False)
```

Add `CellRender` to `__all__`. The defaults keep `assess_row` and every `RowView(...)` caller working.

### `render.py` (new; imports `model`, `assess.relations.RELATIONS`; `ColumnSpec` only under `TYPE_CHECKING` — `columns/basic.py` imports `publish`, so no runtime import of the `columns` package here)

```python
def render_cell(spec: ColumnSpec, row: RowView, dimmed: bool) -> CellRender
def render_values(row: RowView, columns: Sequence[ColumnSpec], dimmed: bool) -> dict[str, CellRender]
def relation_parts(row: RowView) -> tuple[str, tuple[str, ...]]   # (joined symbols, text lines)
def render_row(row: RowView, columns: Sequence[ColumnSpec]) -> RowView   # uses row.dimmed; for tests / helpers
def make_finisher(columns: Sequence[ColumnSpec]) -> Callable[[RowView, bool], RowView]
def cell(row: RowView, spec: ColumnSpec) -> CellRender   # lookup with fallback
```

### `view_modes.py`

```python
Finisher = Callable[[RowView, bool], RowView]
def is_dimmed(row: RowView, mode: ViewMode, links: LinkIndex) -> bool   # renamed from _dimmed
def apply_highlight(rows, mode, links, finish: Finisher | None = None) -> tuple[RowView, ...]
```

### `publish.py`

- `scope_rows = apply_highlight(assessed, mode, links, finish=make_finisher(registries.columns))`
- `apply_filters(..., columns=_filter_lookups(filterable))` with

```python
def _filter_lookups(ids: Iterable[str]) -> dict[str, ValueFn]
    # {cid: lambda row, cid=cid: row.render[cid].filter_values or () for cid in ids}
    # bind cid per lambda (default argument or functools.partial) — no late binding of the last id
```

### `filters.py`

`distinct_values(rows, spec)`: per row use `row.render[spec.id].filter_values` when present, else `spec.filter_values(row)` (unchanged result).

### `columns/base.py`

Docstring of `ColumnSpec`: "The render stage calls these once per snapshot; cell functions do not read `dimmed` (greying is the render stage's `grey` flag)."

### `tests/hub/conftest.py`

`make_row(**overrides)`: pop an optional `columns` keyword (default `COLUMNS`), build the `RowView`, `return render_row(row, columns)`. `render_row` changes only `render`, `relation_prefix` and `relation_lines` (and `dimmed` to its own value), so an `inline_action=...` override is kept. Keep the change to a few lines (file is at 736 of 750 lines).

## HOW

- Single `dataclasses.replace` per row: the finisher sets `dimmed`, `render`, `relation_prefix`, `relation_lines`.
- `cell()` fallback (`render_cell(spec, row, row.dimmed)` when `spec.id not in row.render`) covers hand-built rows with test-only columns; production rows always carry every column of `Registries.columns`.

## ALGORITHM

```text
render_cell(spec, row, dimmed):
    colour = spec.background(row) or None
    chip   = spec.chip(row) if spec.chip else None;  link = spec.link(row) if spec.link else None
    fv     = tuple(spec.filter_values(row)) if spec.filter_values else None
    grey   = dimmed or bool(row.stale & spec.parts)
    return CellRender(spec.text(row), colour, grey, spec.sort_key(row), fv, link or None, chip or None)

make_finisher(columns) -> finish(row, dimmed):
    prefix, lines = relation_parts(row)       # from row.cells.get(RELATIONS) or ()
    return replace(row, dimmed=dimmed, render=render_values(row, columns, dimmed),
                   relation_prefix=prefix, relation_lines=lines)
```

`apply_highlight`: `finish(row, is_dimmed(...))` when `finish` is given, else today's `replace(row, dimmed=...)`.

## DATA

- `RowView.render`: `{column id: CellRender}` for every column passed to the finisher.
- `relation_parts`: `("".join(r.symbol), tuple(r.text))`; `("", ())` without relations.

## Tests (write first)

`tests/hub/core/test_render.py`:
- `render_cell` copies text / sort key / link / chip / filter values from the spec; `colour` `None` when `background` returns `""` or `None`.
- `grey` true for `dimmed=True`; true when `row.stale & spec.parts`; false otherwise.
- `relation_parts` joins symbols in order and returns the `text` lines; empty without `RELATIONS`.
- `cell` returns the stored value; falls back to computing for a column missing from `row.render`.
- `make_finisher` sets `dimmed` and render values in one row; rows with different `render` but equal other fields compare equal.
- `build_snapshot` (fixtures from `tests/hub/core/test_publish.py`) gives every `scope_rows` row a `render` entry for every column of `Registries.columns`, and grey matches `dimmed` in a dimming view mode.

`tests/hub/core/test_view_modes.py`: `apply_highlight(..., finish=...)` calls the finisher with the computed `dimmed` per row.

`tests/hub/core/test_filters.py`: `distinct_values` gives the same counts for rows with and without `render`.

`tests/hub/core/test_publish.py`: `build_snapshot` with column filters on two filterable columns, each excluding a value only its own column has → each filter drops exactly the rows with that value in its own column (catches `_filter_lookups` binding every lookup to one column id).

## Checks

Format, mypy, ruff; pytest (unit filter) on `tests/hub/core/test_render.py tests/hub/core/test_view_modes.py tests/hub/core/test_filters.py tests/hub/core/test_publish.py tests/hub/core/test_publish_column_filters.py tests/hub/core/test_column_filters.py`; then the full unit suite and `markers=["hub_ui_integration"]` on `tests/hub/ui/` (make_row changed). Commit: `feat(hub): precompute render-ready cell values at publish (#1662)`.
