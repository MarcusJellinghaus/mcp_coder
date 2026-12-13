# Step 3 — Group switch off only removes the group

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`)
only. Write the tests first, then the change. Only the off case changes;
with `show_favourites` on, pinned / starred rows still pass every Show
button. The toolbar button stays until step 4. One commit.

## WHERE

- `src/mcp_coder/hub/core/filters.py` — `_passes`, module / `Filters` / `_passes` docstrings, import
- `src/mcp_coder/hub/ui/favourite_dialog.py` — `HIDDEN_MESSAGE`
- Tests: `tests/hub/core/test_filters.py`, `tests/hub/core/test_publish_favourites.py`,
  `tests/hub/core/test_publish_pr_rows.py`

## WHAT

```python
def _passes(row: RowView, filters: Filters) -> bool: ...   # signature unchanged
```

- Remove the `if set(row.selected_by) <= FAVOURITE_SELECTORS: return False`
  branch; drop `FAVOURITE_SELECTORS` from the import.
- Docstrings: `show_favourites` is the Pinned & starred group switch. On:
  pinned / starred rows pass every Show button. Off: no group; they are
  checked like any row.
- `HIDDEN_MESSAGE = "starred — hidden by a Show button or a column filter"`.

## ALGORITHM

```
if is_favourite(row) and filters.show_favourites: return True
if row.category is None: return True
... unchanged Show bot / human / unassigned checks ...
```

## DATA

`apply_filters` returns the same tuple type; with the switch off a row picked
only by `pinned` / `starred` is kept unless a Show button or column filter
hides it.

## Tests first

- `tests/hub/core/test_filters.py`: replace
  `test_show_favourites_off_drops_favourite_only_rows` with a test that, for
  `("pinned",)`, `("starred",)`, `("pinned", "starred")`, a
  `human_action` / `me` row is kept with `Filters(show_favourites=False)` and
  dropped with `Filters(show_favourites=False, show_human=False)`. Keep the
  "on passes every Show toggle" and "off other rows follow Show toggles" tests.
- `tests/hub/core/test_publish_favourites.py`:
  `test_show_favourites_off_has_no_favourites_group` — no `FAVOURITES_KEY`
  group, and the group keys are `{KEY1, KEY2, ("owner/repo", 3), ("owner/repo", 4)}`
  (the pinned-only and starred-only rows stay listed).
- `tests/hub/core/test_publish_pr_rows.py` (~line 181): rename
  `test_favourite_only_pr_row_hidden_with_show_favourites_off` to
  `test_starred_only_pr_row_stays_in_pr_group_with_show_favourites_off`; with
  the same setup (`PR_A7` picked only by the local-favourite selector,
  `filters.show_favourites` off) assert
  `_children(snapshot, PR_GROUP_KEY) == [PR_A7, PR_A8]` and
  `FAVOURITES_KEY not in [group.key for group in snapshot.groups]`.
