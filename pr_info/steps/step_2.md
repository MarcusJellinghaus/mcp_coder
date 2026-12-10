# Step 2 — Show unassigned never hides a red-or-higher row

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only.
> Write the test first (TDD), then change `filters._passes`. Run mypy, ruff and
> the pytest unit filter on `tests/hub/core/test_filters.py`, then the full unit
> suite once. Format the code and produce exactly one commit for this step.

## WHERE

- `src/mcp_coder/hub/core/filters.py` (`_passes`, module docstring)
- `tests/hub/core/test_filters.py`
- `docs/hub/requirements.md` (R-03)
- `docs/hub/data-model.md` (Show-filter exemption)

## WHAT

`_passes(row: RowView, filters: Filters) -> bool` — signature unchanged. Only the
final Show-unassigned check changes.

## HOW

- Import `Attention` from `.model` (next to `RowView`).
- Change only the last `return` of `_passes`; leave every earlier check
  (favourites, `category is None`, Show bot, Show human, and any rule #1721 added
  if it has merged) untouched. Do not add an early `return True`.

## ALGORITHM

```
past_01 = row.status is not None and not row.status.default
hidden = (past_01 and row.assignment == "none"
          and not filters.show_unassigned
          and row.attention < Attention.RED)
return not hidden
```

## DATA

`bool`, as today.

## Tests (write first) — `tests/hub/core/test_filters.py`

One parametrised test, `make_row(status=STATUS_04, category="human_action",
assignment="none", attention=level)` (`make_row` already accepts `attention=`):

| case | filters | expected |
|---|---|---|
| NONE | `Filters(show_unassigned=False)` | hidden |
| YELLOW | `Filters(show_unassigned=False)` | hidden |
| RED | `Filters(show_unassigned=False)` | shown |
| DARK_RED | `Filters(show_unassigned=False)` | shown |
| RED | `Filters(show_human=False, show_unassigned=False)` | hidden (Show human still applies — no early return) |

The existing truth table keeps passing unchanged (its rows have `Attention.NONE`).

## Docstrings and docs

- `filters.py` module docstring: Show unassigned has a second exemption — rows
  with attention red or higher are never hidden by it.
- `_passes` docstring: same sentence after the status-01 sentence.
- `docs/hub/requirements.md` R-03: append "A row with attention red or higher is
  not hidden by Show unassigned; an unassigned row at a session-eligible human
  step is yellow (`nobody assigned — no session will start`)."
- `docs/hub/data-model.md`: where the Show-filter exemption is described
  (favourites paragraph ~line 158, and/or the `category`, `assignment` row of
  the RowView table), add that Show unassigned also exempts rows with
  `attention >= RED`.

## Checks

mypy, ruff, pytest (targeted, then full unit suite once), format, one commit:
`feat(hub): keep red unassigned rows visible with Show unassigned off`.
