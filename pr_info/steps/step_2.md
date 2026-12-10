# Step 2 — Show unassigned never hides a red-or-higher row

## Prerequisite: #1721 merged

Do not start this step until #1721 has merged. First rebase the branch onto
`main` with #1721 included. #1721 rewrites the text this step edits (`filters.py`
module and `_passes` docstrings, `_passes` itself, `test_filters.py`, the
Show-filter exemption sentence in `docs/hub/data-model.md`); every edit below is
made on top of #1721's wording, not the pre-#1721 text.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only.
> Check #1721 has merged and rebase onto `main` first (see Prerequisite).
> Write the tests first (TDD), then change `filters._passes`. Run mypy, ruff and
> the pytest unit filter on `tests/hub/core/test_filters.py` and
> `tests/hub/core/test_notify.py`, then the full unit
> suite once. Format the code and produce exactly one commit for this step.

## WHERE

- `src/mcp_coder/hub/core/filters.py` (`_passes`, module docstring)
- `tests/hub/core/test_filters.py`
- `tests/hub/core/test_notify.py` (tray acceptance test only)
- `docs/hub/requirements.md` (R-03)
- `docs/hub/data-model.md` (Show-filter exemption)

## WHAT

`_passes(row: RowView, filters: Filters) -> bool` — signature unchanged. Only the
final Show-unassigned check changes.

## HOW

- Import `Attention` from `.model` (next to `RowView`).
- Change only the final Show-unassigned check of `_passes`; leave every earlier
  check (#1721's favourites / Show favourites rule, `category is None`, Show
  bot, Show human) untouched. Do not add an early `return True`.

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

## Tests (write first) — `tests/hub/core/test_notify.py` (tray acceptance)

No production change in `notify.py`; this pins the issue's tray criterion. One
parametrised test built with `make_snapshot(rows=...)` and `make_row(...)`
(non-context rows): an unowned row (`assignment="none"`,
`attention=Attention.YELLOW`, `attention_reasons=(UNOWNED_REASON,)`), with and
without a second row at `Attention.RED`. Give the two rows distinct keys
(`key=(DEFAULT_REPO, 1)` for the unowned row, `key=(DEFAULT_REPO, 2)` for the red
row): `notify.compared_rows` maps rows by `row.key`, so with the shared
`make_row` default the yellow row would be dropped and never compared.

| case | rows | `worst_level` | `attention_count` |
|---|---|---|---|
| unowned only | yellow unowned | YELLOW | 0 |
| with a red row | yellow unowned + red | RED | 1 (the red row only) |

Also assert no notification for the unowned row: `diff(prev, new)` where `prev`
has the unowned row at `Attention.NONE` and `new` has it yellow returns `[]`.

## Docstrings and docs

All on top of #1721's wording (see Prerequisite):

- `filters.py` module docstring: add that Show unassigned never hides a row
  with attention red or higher.
- `_passes` docstring: same sentence, next to the status-01 sentence.
- `docs/hub/requirements.md` R-03: append "A row with attention red or higher is
  not hidden by Show unassigned; an unassigned row at a session-eligible human
  step is yellow (`nobody assigned — no session will start`)."
- `docs/hub/data-model.md`: in the Show-filter exemption sentence as #1721
  revised it (favourites paragraph, ~line 158), and/or the `category`,
  `assignment` row of the RowView table, add that Show unassigned also exempts
  rows with `attention >= RED`.

## Checks

mypy, ruff, pytest (targeted, then full unit suite once), format, one commit:
`feat(hub): keep red unassigned rows visible with Show unassigned off`.
