# Step 6 — Dismiss and Clear actions plus the View menu entry

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` only (steps 1–5 are done: `RowMemory.seen_active_open` and `is_kept_merged` exist).
> Follow TDD: write the tests first, then the code. Run the code quality checks from `.claude/CLAUDE.md` (mypy, ruff, the targeted pytest run with the unit marker filter), format, and make exactly one commit.

## WHERE

- New: `src/mcp_coder/hub/core/actions/kept_merged.py`
- `src/mcp_coder/hub/core/actions/__init__.py` (register)
- `src/mcp_coder/hub/core/ui_registry.py` (`MENU_ENTRIES`)
- New: `tests/hub/core/actions/test_kept_merged.py`
- `tests/hub/core/test_ui_registry.py` (`test_menu_entries_registered` pin)

## WHAT

```python
def _forget(memory: RowMemory) -> RowMemory:
    """Reset ``seen_active_open``: the ``kept_merged`` selector stops picking the issue."""

def _applies_dismiss(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row is kept only because it was merged during this run."""

def _dismiss(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return one memory update for the row."""

def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool: ...

def _clear(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return one memory update per kept row in ``ctx.snapshot.scope_rows``."""

DISMISS_MERGED = Action(id="dismiss_merged", label="Dismiss merged/closed issue",
                        order=128, scope="row", applies=_applies_dismiss, run=_dismiss)
CLEAR_MERGED = Action(id="clear_merged", label="Clear merged rows",
                      order=25, scope="global", applies=_always, run=_clear)
```

## HOW

- `ACTIONS`: insert `CLEAR_MERGED` after `FULL_REFRESH`, and `DISMISS_MERGED` right before `HISTORY` (`ACTIONS[-1] is HISTORY` stays true). Don't reuse the orders 70, 125 or 130 (pins in `test_merge.py`, `test_assign.py` and `test_issue_history.py`).
- `MENU_ENTRIES`: add `MenuEntry("View", "clear_merged", "Clear merged rows", 30, "clear_merged")` after `full_refresh`. If another View entry already uses order 30 (#1721 may have landed), use the next free order and pin that one in the test.
- No engine change: the engine merges `ActionResult.memory` for every action and republishes afterwards. Menu actions run without an `applies` check, so Clear applies always and reports when there is nothing to clear.
- Module docstring: Dismiss applies only to rows kept by `kept_merged`, never to open issues or to closed session rows, which stay so the session cleanup is not missed. Nothing is persisted.

## ALGORITHM

```
_applies_dismiss: return row is not None and is_kept_merged(row)
_dismiss:  if row is None or not is_kept_merged(row): return ActionResult(ok=False, message="not a merged row")
           return ActionResult(ok=True, memory={row.key: _forget})
_clear:    keys = [r.key for r in ctx.snapshot.scope_rows if is_kept_merged(r)]
           if not keys: return ActionResult(ok=True, message="no merged rows")
           return ActionResult(ok=True, message=f"cleared {len(keys)} merged row(s)", memory={k: _forget for k in keys})
```

## DATA

`ActionResult.memory: dict[IssueKey, MemoryUpdate]`, where each update is `dataclasses.replace(memory, seen_active_open=False)`.

## Tests (write first)

- `_applies_dismiss`:
  - True for `selected_by=("kept_merged",)`;
  - False for `("active",)` (open issue), for `("active", "kept_merged")` (closed session row), for `("all_open",)` and for `None`.
- `_dismiss`: the result's update resets the marker and keeps `last_pr_number`.
- `_clear`: with a snapshot whose `scope_rows` hold two kept rows and one active row, it returns updates for exactly the two kept keys. This works for an All-view snapshot too. With no kept rows → ok, no updates.
- End to end (`EngineFactory` or `EngineState` + `select_kept_merged`): after Dismiss or Clear is merged, the selector no longer picks the key on the next publish.
- Registry:
  - both actions are in `ACTIONS`;
  - `ACTIONS[-1] is HISTORY`;
  - `{entry.action_id for entry in MENU_ENTRIES} <= ids` (existing test);
  - update the `test_menu_entries_registered` pin.
