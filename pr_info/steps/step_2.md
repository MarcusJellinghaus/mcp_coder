# Step 2 — Column-filter functions in `filters.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Write the tests first, then the code. Run format, pylint, mypy and the fast pytest
> set; everything must pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/filters.py`
- New test: `tests/hub/core/test_column_filters.py`
  (`tests/hub/core/test_filters.py` stays unchanged and must still pass — it calls
  `apply_filters(rows, filters)` positionally).

## HOW

- **Import cycle** (`columns/basic` → `publish` → `filters`): import `ColumnSpec` only under
  `if TYPE_CHECKING:` (from `.columns.base`). Every runtime argument is a plain mapping or
  a function.
- Module docstring: extend to mention the column filters.

## WHAT

```python
ValueFn = Callable[[RowView], Sequence[str]]
COLUMN_FILTERS_KEY = "column_filters"   # hub.json key

def filterable_columns(columns: Iterable[ColumnSpec]) -> dict[str, ValueFn]:
    """Return {column id: filter_values} of the columns that have one."""

def row_passes(
    row: RowView,
    column_filters: Mapping[str, AbstractSet[str]],
    columns: Mapping[str, ValueFn],
) -> bool:
    """A row passes when, per filtered column, at least one value is not excluded."""

def distinct_values(rows: Iterable[RowView], spec: ColumnSpec) -> Counter[str]:
    """Count rows per value of ``spec``; a row counts once per distinct value."""

def clean_column_filters(raw: object) -> dict[str, tuple[str, ...]]:
    """Validate a hand-editable ``column_filters`` value."""

def merge_column_filters(
    old: object, new: Mapping[str, Sequence[str]], ids: AbstractSet[str]
) -> dict[str, list[str]]:
    """Replace the entries of ``ids`` with ``new``; keep every other (dormant) entry."""

def apply_filters(
    rows: Sequence[RowView],
    filters: Filters,
    *,
    column_filters: Mapping[str, Sequence[str]] | None = None,
    columns: Mapping[str, ValueFn] | None = None,
) -> tuple[RowView, ...]:
```

## ALGORITHM

```
row_passes:
    for cid, excluded in column_filters.items():
        fn = columns.get(cid); if fn is None: continue          # dormant
        values = fn(row) or ("",)
        if all(v in excluded for v in values): return False
    return True

clean_column_filters(raw):
    if not isinstance(raw, Mapping): return {}
    for each (k, v) with str k and v list/tuple: keep sorted(set(s for s in v if isinstance(s, str)))
    drop keys whose result is empty

merge_column_filters(old, new, ids):
    kept = {k: v for k, v in clean(old).items() if k not in ids}
    fresh = {k: v for k, v in clean(new).items() if k in ids}
    return {k: list(v) for k, v in (kept | fresh).items()}

apply_filters:
    cols = columns or {}
    active = {cid: frozenset(ex) for cid, ex in (column_filters or {}).items() if ex and cid in cols}
    return tuple(r for r in rows if _passes(r, filters) and (not active or row_passes(r, active, cols)))
```

`_passes` (Show toggles with the favourites exemption) stays unchanged; the column check has
no favourites exception.

## DATA

- Stored form (`hub.json`): `{"repo": ["b"], "pr": ["", "merged"]}` — excluded values,
  sorted, no duplicates, no empty lists.
- `clean_column_filters` returns `dict[str, tuple[str, ...]]`; it must accept
  `MappingProxyType` (what `Settings.get` returns) and `None`.
- `distinct_values` returns `collections.Counter[str]`; empty values map to `""`.

## Tests first (`tests/hub/core/test_column_filters.py`)

- `row_passes`: single value excluded → False; not excluded → True; multi-value row stays
  while any value is not excluded and goes when all are; empty value tuple / `("",)` matches
  `""` (Blanks); a filter for a column id missing from `columns` (dormant) is ignored.
- `distinct_values`: counts per value; a row with `("a", "a")` counts once for `a`;
  blanks counted under `""`.
- `clean_column_filters`: non-mapping → `{}`; non-string values dropped; non-list value
  dropped; empty list removes the key; duplicates removed and sorted; `MappingProxyType`
  input works.
- `merge_column_filters`: replaces registered ids, keeps dormant ids, drops a registered id
  absent from `new` (Clear), ignores unregistered ids in `new`; `old=None` works.
- `apply_filters`: positional `(rows, filters)` unchanged; empty mapping keeps all rows;
  a filtered-out favourite is dropped (no favourites exception in the column stage) while
  a favourite still passes the Show toggles; `filterable_columns(COLUMNS)` keys are
  `{"repo", "status", "pr", "jenkins"}`.
