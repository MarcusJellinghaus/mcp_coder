# Step 2 — Remove the inline-button path (Merge only in the right-click menu)

## LLM prompt

Read `pr_info/steps/summary.md` (design change 1), then implement this step (`pr_info/steps/step_2.md`) only. Update the tests first, then remove the code. `RowView.inline_action` takes part in row equality: remove it everywhere in this one commit.

## WHERE

Source:
- `src/mcp_coder/hub/core/actions/base.py` — drop `Action.inline` and `inline_action()`.
- `src/mcp_coder/hub/core/actions/merge.py` — drop `inline=True` (`MERGE`) and `inline=False` (`MERGE_PR`).
- `src/mcp_coder/hub/core/render.py` — `make_finisher(columns)`; drop the `Action, inline_action` / `HubSnapshot` imports if unused; docstring without `inline_action`.
- `src/mcp_coder/hub/core/publish.py` — drop `Registries.actions` (and its docstring sentence about inline candidates; keep the "nothing under `actions/` or `assess/` may import this module" note), the `provisional` snapshot and its comment, the `Action` and `empty_snapshot` imports; `finish = make_finisher(registries.columns)`.
- `src/mcp_coder/hub/core/engine.py` — stop passing `actions=` to `Registries(...)`; keep `actions` for the action runner.
- `src/mcp_coder/hub/core/model.py` — drop `RowView.inline_action`.
- `src/mcp_coder/hub/core/assess/base.py`, `src/mcp_coder/hub/core/pr_rows.py` — drop `inline_action=None` and the docstring mention.
- `src/mcp_coder/hub/ui/tree_model.py` — `HubTreeModel.__init__(self, columns, parent=None)`; drop `_action_by_id`, `INLINE_ACTION_ROLE` (constant, `__all__`, `_SERVED_ROLES`, `_row_data` branch), the `Action` import; docstrings of the class, `data()` and `_NEXT_ACTION` ("Column id with the attention legend header tooltip"). `_NEXT_ACTION` stays.
- `src/mcp_coder/hub/ui/delegate.py` — drop `inline_clicked`, `button_rect`, `editorEvent`, the button branch in `paint` (fall back to `super().paint`), `_PADDING`, unused imports (`Action`, `INLINE_ACTION_ROLE`, `QAbstractItemModel`, `QStyleOptionButton`); module and class docstrings without the button.
- `src/mcp_coder/hub/ui/main_window.py` — `HubTreeModel(self._columns, parent=self)`; drop `self._delegate.inline_clicked.connect(self._on_inline)`; drop the `actions` import if unused.
- `src/mcp_coder/hub/ui/window_actions.py` — drop `_on_inline`; module / class docstrings without "inline button".
- `vulture_whitelist.py` — drop `_.inline_action` and `_.editorEvent` (keep the other names on those lines).

Docs:
- `docs/hub/requirements.md` — R-42: Merge in the row's context menu, Next Action `ready to merge` signals it; design principles "Merge button only on a mergeable PR" and "One inline action per row" rewritten (no inline buttons; actions in the context menu, Next Action says what to do).
- `docs/hub/open-decisions.md` — D-97: "H1b owns the main window and context menu".
- `docs/hub/data-model.md` — layer 4 row ("Qt roles, tint, greying"), `merge_ready` "shown as" (`ready to merge` / context-menu Merge), §4.10 (`inline_action` removed from the field table and the render-stage sentence).
- `docs/hub/architecture.md` — action registry row, U1 render values, the 10,000-rows risk row (no inline button).
- `docs/hub/data-inventory/pr.md` (`merge_ready` row), `docs/hub/data-inventory/row-view.md` (drop the `inline_action` row).

## WHAT

```python
def make_finisher(columns: Sequence[ColumnSpec]) -> Callable[[RowView, bool], RowView]:
    """Sets ``dimmed``, ``render``, ``relation_prefix`` and ``relation_lines``."""

class HubTreeModel(QAbstractItemModel):
    def __init__(self, columns: Sequence[ColumnSpec], parent: QObject | None = None) -> None: ...
```

## HOW

- `make_finisher`'s `finish` is the old one without the inline resolution: one `dataclasses.replace(row, dimmed=…, render=…, relation_prefix=…, relation_lines=…)`.
- `CellDelegate.paint`: chip cell → link cell → `super().paint(...)`.
- Every caller of `HubTreeModel` passing a third positional argument or `[]` as second is fixed (`main_window.py` passes `parent=self`; `tests/hub/ui/test_scale.py` drops `[]`).

## DATA

- `RowView` loses one field; nothing else changes shape.

## Tests (update first)

- Delete: `tests/hub/core/actions/test_base.py` inline section (and its import / docstring mention); `test_render.py` inline section and `test_render_row_keeps_the_inline_action`; `test_publish.py` `test_inline_action_*`; `test_delegate.py` button / `INLINE_ACTION_ROLE` / `inline_clicked` tests and their helpers; `test_window_actions.py` inline section and `_inline_snapshot`; `test_work_groups.py` inline section (module docstring too).
- Remove `inline=` keywords and `.inline is …` assertions: `test_assign.py`, `test_dependabot.py`, `test_favourites.py`, `test_issue_history.py`, `test_open_pr.py`, `test_merge.py`, `test_merge_pr.py`, helpers in `test_window_actions.py` / `test_delegate.py`.
- Remove `inline_action`: `tests/hub/builders.py`, `test_pr_rows.py`, `tests/hub/core/assess/test_base.py`, `test_publish_footer_only.py` (assertion and `actions=` in `_real_registries`).
- `test_scale.py`: no `actions=` in `Registries`, `HubTreeModel(sorted(...))`, module docstring without "the inline action adds ~0.1 s".
- `test_merge_ui.py`: replace both tests with
  - `test_next_action_cell_has_no_button`: the delegate has no `inline_clicked` / `button_rect` and the Next Action cell's data has no inline role (e.g. `not hasattr(window._delegate, "inline_clicked")`);
  - `test_right_click_merge_asks_and_runs_only_on_yes` (parametrized No / Yes): `menu = window.row_menu(window.model.index_of(KEY))`, trigger the entry with text `"Merge"`, assert the confirm text `"Squash-merge PR #7 into main?"`, the runner calls and, on Yes, the footer `NOT_MERGED` message — the assertions of the old click test.
