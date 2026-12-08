# Step 3 — Publish: `Registries.columns`, `HubSnapshot.column_filters`, filter stage

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly.
> Write the tests first, then the code. Run format, pylint, mypy, the fast pytest set and
> `run_pytest_check(extra_args=["-n", "0", "tests/hub/ui/test_scale.py"], markers=["hub_ui_integration"])`;
> everything must pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/model.py` — `HubSnapshot`
- `src/mcp_coder/hub/core/publish.py` — `Registries`, `build_snapshot`
- `docs/hub/data-model.md` — §4.11
- `tests/hub/ui/test_scale.py` — `_registries` + new test
- New test: `tests/hub/core/test_publish_column_filters.py`

## WHAT

```python
# model.py — last field of HubSnapshot (after config_error)
column_filters: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
"""Excluded values per registered filterable column (dormant filters left out)."""

# publish.py
@dataclass(frozen=True)
class Registries:
    ...
    columns: Sequence[ColumnSpec] = ()    # ColumnSpec under TYPE_CHECKING only
```

`empty_snapshot` and `tests.hub.conftest.make_snapshot` keep working through the default.

## HOW

- `publish.py` imports `ColumnSpec` only under `TYPE_CHECKING` (import cycle via
  `columns/basic.py` → `publish`). Import `filterable_columns`, `clean_column_filters`,
  `COLUMN_FILTERS_KEY` from `.filters`.
- Update the module docstring stage list ("filters" → "Show + column filters").

## ALGORITHM (in `build_snapshot`, replacing the `rows = apply_filters(...)` line)

```
filterable = filterable_columns(registries.columns)          # once per publish
stored = clean_column_filters(settings.get(COLUMN_FILTERS_KEY, {}))
column_filters = {cid: ex for cid, ex in stored.items() if cid in filterable}
rows = apply_filters(scope_rows, Filters.from_settings(settings),
                     column_filters=column_filters, columns=filterable)
HubSnapshot(..., column_filters=column_filters)
```

Grouper and `lift_favourites` already run on `rows`, so filtered members / favourites leave
their groups; a group with no passing member disappears.

## DATA

- `snapshot.scope_rows`: unchanged (before any filter) — the popup's value source.
- `snapshot.rows`: Show toggles and column filters applied.
- `snapshot.column_filters`: `{column_id: tuple(excluded)}` for registered filterable ids only.

## Docs (`docs/hub/data-model.md` §4.11)

- `rows` row: "`scope_rows` that pass the Show filters and the column filters (`row_passes`)".
- New row after `config_error`: `column_filters` | `Mapping[str, tuple[str, ...]]` |
  `hub.json` `column_filters` (§4.12), registered filterable columns only; filter-icon marks
  and the `filters_active` footer segment | R-108.
- §4.12 unchanged.

## Tests first

`tests/hub/core/test_publish_column_filters.py` (pattern of `tests/hub/core/test_publish.py`:
`PublishInputs` with `Settings({...})`, `Registries` built locally with
`columns=[REPO_COLUMN]` or a small `ColumnSpec` with `filter_values`):

- Settings `{"column_filters": {"repo": ["b"]}}`, issues in repos `a` and `b` → `rows` only
  repo `a`; `scope_rows` still both; `snapshot.column_filters == {"repo": ("b",)}`.
- Dormant key `{"gone": ["x"]}` → no effect on rows, absent from `snapshot.column_filters`.
- No columns registered (`Registries` without `columns`) → nothing filtered, field empty.
- Filter on a column with `default_visible=False` still applies (core has no visibility).
- A favourite whose value is excluded is not in `rows` nor in the Favourites group
  (use the favourites setup from `tests/hub/core/test_publish.py` / `rows/test_favourites.py`).
- Hand-edited invalid value (`{"repo": "b"}`) → ignored, no exception.

`tests/hub/ui/test_scale.py`:

- `_registries()` passes `columns=COLUMNS` (import `from mcp_coder.hub.core.columns import COLUMNS`).
- New `test_publish_10k_rows_with_column_filter_under_bound`: inputs with
  `Settings({"view_mode": "all", "column_filters": {"repo": ["repo0"]}})`; assert
  `len(snapshot.rows) == (REPOS - 1) * ISSUES_PER_REPO`, `len(snapshot.scope_rows) == REPOS * ISSUES_PER_REPO`;
  time bound `BOUND_SECONDS` asserted only when `_timing_checked()`.
  `test_publish_10k_rows_under_bound` stays unchanged.
