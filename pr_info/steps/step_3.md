# Step 3 — Inline action at publish time (rule U1)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`). Step 2 is done (`hub/core/render.py`, `make_finisher`). Implement only this step with TDD: tests first, then code. Run the checks, then commit once.

## WHERE

- Modify: `src/mcp_coder/hub/core/actions/base.py`, `render.py`, `publish.py`, `engine.py`, `assess/base.py`, `src/mcp_coder/hub/ui/tree_model.py`
- Tests: `tests/hub/core/actions/test_base.py`, `tests/hub/core/test_render.py`, `tests/hub/core/test_publish.py`, `tests/hub/core/assess/test_base.py`, `tests/hub/ui/test_delegate.py`, `tests/hub/ui/test_merge_ui.py`, `tests/hub/ui/test_window_actions.py`, `tests/hub/ui/test_work_groups.py`, `tests/hub/ui/test_scale.py` (`_registries` passes `actions`)

## WHAT

### `actions/base.py`

```python
def inline_action(actions: Sequence[Action], row: RowView, snapshot: HubSnapshot) -> Action | None:
    """Return the applicable inline row action with the lowest ``order``."""
```
Moved verbatim from `hub/ui/tree_model.py` (remove it there and from its `__all__`).

### `render.py`

```python
def make_finisher(
    columns: Sequence[ColumnSpec],
    actions: Sequence[Action] = (),
    snapshot: HubSnapshot | None = None,
) -> Callable[[RowView, bool], RowView]
```
When `actions` and `snapshot` are given, the finisher also sets `inline_action=(action.id if action else None)` where `action = inline_action(actions, row, snapshot)`. Without them it keeps the row's existing `inline_action` unchanged, so `render_row` (no actions) keeps the value given to `make_row(..., inline_action=...)` and to step 12's `_rebuilt` rows.

### `publish.py`

- `Registries.actions: Sequence[Action] = ()` (runtime import `from .actions.base import Action` — safe: no module under `actions/` or `assess/` imports `publish` or `columns`; keep it that way).
- Provisional snapshot before the highlight stage:

```python
provisional = dataclasses.replace(
    empty_snapshot(mode, now), issues=issues, global_facts=global_facts, links=links
)
finish = make_finisher(registries.columns, registries.actions, provisional)
```

### `engine.py`

`Registries(..., actions=tuple(actions))`.

### `assess/base.py`

Remove `RowDraft.inline_action` and `inline_action=draft.inline_action` in `assess_row` (`RowView.inline_action` keeps its value `None` until the render stage; pass `inline_action=None`).

### `ui/tree_model.py`

- `__init__`: `self._action_by_id = {action.id: action for action in actions}`.
- `data()`, `INLINE_ACTION_ROLE` on the Next Action column: `return self._action_by_id.get(row.inline_action) if row.inline_action else None`.
- Drop the `applicable_actions` import if unused.

## HOW

`MERGE` is the only `inline=True` action and its `applies` ignores the snapshot; other actions get a snapshot without rows (provisional). `_row_actions` (context menu) is unchanged: it still uses `model.snapshot`.

## ALGORITHM

```text
finish(row, dimmed):
    if actions and snapshot:
        action = inline_action(actions, row, snapshot)
        inline = action.id if action else None
    else:
        inline = row.inline_action          # unchanged without actions (render_row, make_row)
    return replace(row, dimmed=..., render=..., relation_prefix=..., relation_lines=...,
                   inline_action=inline)
```

## DATA

`RowView.inline_action: str | None` — action id; the UI maps it to `Action` via `_action_by_id`.

## Tests (write first)

- `tests/hub/core/actions/test_base.py`: move `test_inline_action_picks_the_lowest_order_applicable_inline_action` and `test_inline_action_none_without_candidates` from `tests/hub/ui/test_delegate.py` (import from `mcp_coder.hub.core.actions.base`; no Qt).
- `tests/hub/core/test_render.py`: finisher with actions + provisional snapshot sets `inline_action` to the lowest-order applicable inline id; without actions `inline_action` is unchanged (`render_row(make_row(inline_action="merge"), COLUMNS).inline_action == "merge"`, and `None` stays `None`).
- `tests/hub/core/test_publish.py`: replace `assert row.inline_action is None` with a test that `Registries(actions=[<inline always-applies action>])` gives every scope row that id, and that `applies` receives a snapshot with the build's `issues` / `links` and no rows; without actions `inline_action` stays `None`.
- `tests/hub/core/assess/test_base.py`: drop the `draft.inline_action = "launch"` case; `assess_row` gives `inline_action is None`.
- `tests/hub/ui/test_merge_ui.py`: use `actions.base.inline_action`.
- `tests/hub/ui/test_delegate.py`, `test_window_actions.py`, `test_work_groups.py`: rows expected to show an inline button get `make_row(..., inline_action="<id>")`; `test_model_without_actions_has_no_inline_action` keeps passing (no actions → `None`).

## Checks

Format, mypy, ruff, `run_lint_imports_check` (no new cycle). Pytest unit filter on the changed core tests; `markers=["hub_ui_integration"]` on the changed UI test files. Full unit suite. Commit: `feat(hub): compute the inline action at publish time (#1662)`.
