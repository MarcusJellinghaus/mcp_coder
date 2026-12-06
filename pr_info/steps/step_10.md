# Step 10 — Window action path: context menu, inline, double-click, status bar, `UI_ACTIONS`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_10.md`. Implement step 10
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Modify `src/mcp_coder/hub/ui/base.py` (`RunAction`, `UiActionHandler`)
- Create `src/mcp_coder/hub/ui/extensions/__init__.py` (`UI_ACTIONS` only in this step)
- Modify `src/mcp_coder/hub/ui/main_window.py`
- Create `tests/hub/ui/test_window_actions.py`

## WHAT

```python
# hub/ui/base.py (Qt-free; imported by extensions, repo_dialog, desktop, text_dialog)
RunAction = Callable[[str, IssueKey | None, RepoName | None], None]   # HubMainWindow.run_action
UiActionHandler = Callable[
    [ActionResult, IssueKey | None, RepoName | None, HubEngineLike, RunAction], None
]

# hub/ui/extensions/__init__.py
from ..base import RunAction, UiActionHandler
UI_ACTIONS: dict[str, UiActionHandler] = {}

# main_window.py
class HubMainWindow(QMainWindow):
    def run_action(self, action_id: str, key: IssueKey | None = None,
                   repo: RepoName | None = None) -> None
    def row_menu(self, index: QModelIndex) -> QMenu | None     # built, not executed
    def _action_done(self, action_id: str, key: IssueKey | None,
                     repo: RepoName | None, result: ActionResult) -> None
    def _trigger(self, action: Action, row: RowView) -> None   # confirm, then run_action
    def _on_inline(self, action_id: str, key: IssueKey) -> None  # lookup, then _trigger
    def _on_double_click(self, index: QModelIndex) -> None
```

## HOW

- One path: context menu, inline button (`delegate.inline_clicked`), double-click,
  and later menu entries (step 11) and the repo dialog call `run_action`.
- `run_action`: `future = engine.run_action(...)`;
  `future.add_done_callback(lambda f: bridge.invoke.emit(lambda: self._action_done(..., f.result())))`
  — never blocks; the callback may run on a worker, `invoke` brings it to the UI thread.
- `_action_done`: `ok=False` → `statusBar().showMessage(result.message, 10_000)`; then,
  for every result (`ok=True` or `ok=False`) →
  `handler = extensions.UI_ACTIONS.get(action_id)` (module attribute at call time) →
  `handler(result, key, repo, engine, self.run_action)`. The handler decides what to
  show for a failed result (e.g. F12's Verify output dialog).
- Row context menu: `tree.setContextMenuPolicy(CustomContextMenu)` →
  `row_menu(index)` → `menu.exec(globalPos)`. Entries =
  `applicable_actions(actions.ACTIONS, row=row, repo=None, snapshot=model.snapshot,
  scope="row")` (label, triggered → `_trigger`). Header rows without a row → no menu.
- `_trigger`: `text = action.confirm(row) if action.confirm else None`; if text →
  `QMessageBox.question(self, action.label, text)`; run only on `Yes`.
- Inline: `delegate.inline_clicked` → `_on_inline(action_id, key)`: look up the `Action`
  by id in `actions.ACTIONS` and the `RowView` by key (`model.index_of(key)` →
  `model.row_view`), then `_trigger(action, row)` — the same path double-click uses,
  so `Action.confirm` is honoured (F9's Merge is inline with a confirm). Unknown id or
  key → nothing.
- Double-click: `spec = columns[index.column()]`; if `spec.double_click` and an action
  with that id is in the applicable row actions of the row → `_trigger(action, row)`.

## ALGORITHM

```
_action_done(action_id, key, repo, result):
    if not result.ok: statusBar().showMessage(result.message, 10_000)
    handler = extensions.UI_ACTIONS.get(action_id)
    if handler is not None: handler(result, key, repo, self._engine, self.run_action)
```

## DATA

- Handlers receive `ActionResult` (incl. `payload`, any `ok`), `IssueKey | None`,
  `RepoName | None`, the engine and the window's `run_action`.

## Tests (write first, `hub_ui_integration`)

Monkeypatch `hub.core.actions.ACTIONS` (module list) before building the window
(`make_hub_window`); script `FakeActionRunner` results:
- `row_menu` lists exactly the applying row actions in registry order; a global action
  is not listed.
- Triggering a menu entry sends `(action_id, row.key, None)` to the runner; an action
  with `confirm` and `QMessageBox.question` patched to `No` sends nothing, `Yes` sends it.
- Inline click (emit `delegate.inline_clicked`) sends the action. With an inline
  action that has `confirm` set and `QMessageBox.question` patched: `No` → nothing is
  sent; `Yes` → the action is sent.
- Double-click on a column whose `ColumnSpec.double_click` names an applying action
  sends it; non-applying → nothing.
- `ok=False` result with `message="boom"` → `statusBar().currentMessage() == "boom"`.
- `UI_ACTIONS` handler (monkeypatched dict) runs on the UI thread after the action, gets
  the `ActionResult` with its `payload`, the row key for a row action, `None` key for a
  global action, the `repo` for `run_action("x", None, RepoName("r"))`, and the engine
  (the handler calls `engine.settings.get(...)` to prove it can call engine methods)
  and a `run_action` callable that sends through the window (calling it reaches the
  runner).
- A `UI_ACTIONS` handler of an action scripted `ok=False, message="nope", payload="out"`
  is still called and receives that result (`ok is False`, `payload == "out"`); the
  status bar also shows `"nope"`.
