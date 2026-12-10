# Step 4 — Row actions Add to / Remove from favourites

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 4** as described in
> `pr_info/steps/step_4.md`. Steps 1–3 are done. Write the tests first, then the code. Run
> mypy, ruff and the tests of the changed modules (unit filter; marker `hub_ui_integration`
> for Qt tests). One commit.

## Goal

The row's right-click menu offers **Add to favourites** or **Remove from favourites** (one at a
time). The row's menu is built from `applicable_actions` in `WindowActions.row_menu`, so
registering the actions in `ACTIONS` is enough; no UI menu code. A row action's `run` cannot
write settings (`ActionContext.settings` is a frozen snapshot), so `run` is a no-op and the
UI handler calls `engine.set_local_favourite`.

## WHERE

- New `src/mcp_coder/hub/core/actions/favourites.py`
- `src/mcp_coder/hub/core/actions/__init__.py` — register in `ACTIONS`
- New `src/mcp_coder/hub/ui/favourite_dialog.py` — for now only `set_favourite_handler`
  (step 6 adds the dialog to the same module)
- `src/mcp_coder/hub/ui/extensions/__init__.py` — `UI_ACTIONS` entries
- Tests: new `tests/hub/core/actions/test_favourites.py`, new `tests/hub/ui/test_favourite_dialog.py`

## WHAT

```python
# core/actions/favourites.py
def _applies_add(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool
def _applies_remove(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool

ADD_FAVOURITE = Action(id="add_favourite", label="Add to favourites", order=130,
                       scope="row", applies=_applies_add, run=_no_op)
REMOVE_FAVOURITE = Action(id="remove_favourite", label="Remove from favourites", order=130,
                          scope="row", applies=_applies_remove, run=_no_op)

# ui/favourite_dialog.py
def set_favourite_handler(
    result: ActionResult, key: IssueKey | None, repo: RepoName | None,
    engine: HubEngineLike, run_action: RunAction, *, on: bool,
) -> None

# ui/extensions/__init__.py — UI_ACTIONS
"add_favourite": partial(set_favourite_handler, on=True),
"remove_favourite": partial(set_favourite_handler, on=False),
```

## HOW

- `run=_no_op` imported from `.menu` (returns `ActionResult(ok=True)`).
- No `busy_label`, no `inline`, no `confirm`. The actions still take the row's slot
  (`engine.run_action`), so they are turned down with "row is busy" while e.g. Merge runs; the
  window shows that failure in the footer.
- `set_favourite_handler` returns at once unless `result.ok` and `key is not None`; then it calls
  `engine.set_local_favourite(key, on)` (fire and forget; the publish updates the tree).
- No double-click binding on the Title column.

## ALGORITHM

```text
_applies_add(row, repo, snapshot):
  issue = snapshot.issues.get(row.key) if row else None
  return issue is not None and issue["state"] == "open" and not is_favourite(row)   # no Add on label or local favourites
_applies_remove(row, repo, snapshot):
  return row is not None and is_local_favourite(row)                               # removes only the local entry
```

## DATA

- A row that is a label and a local favourite: Remove offered, Add not; after Remove it stays in
  Favourites (label) and loses `★`.
- A closed issue (e.g. a session row): no Add.

## Tests (write first)

`tests/hub/core/actions/test_favourites.py`:
- `applies` per state: plain open row → Add only; closed issue → neither; label favourite →
  neither; local favourite → Remove only; label + local → Remove only; `row=None` → neither.
- `run` returns `ok=True` and changes nothing (no facts, no refresh).
- both ids are in `ACTIONS`; `applicable_actions(..., scope="row")` lists exactly one of them.

`tests/hub/ui/test_favourite_dialog.py` (module header like `tests/hub/ui/test_favourites.py`:
`pytestmark = pytest.mark.hub_ui_integration` and `pytest.importorskip("PySide6.QtWidgets")`,
because step 6 adds Qt imports to the module under test):
- ok result → `FakeEngine.local_favourites_set == [(key, True)]` / `[(key, False)]`.
- failed result → no call. `key=None` → no call.
- `UI_ACTIONS` maps both ids.
