# Step 7 — Inline-button delegate

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`. Implement step 7
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Modify `src/mcp_coder/hub/ui/tree_model.py` (`inline_action`, `INLINE_ACTION_ROLE`,
  model takes the action list)
- Create `src/mcp_coder/hub/ui/delegate.py`
- Create `tests/hub/ui/test_delegate.py`
- Modify `vulture_whitelist.py` (`paint`, `editorEvent`)

## WHAT

```python
# tree_model.py
INLINE_ACTION_ROLE: int = Qt.ItemDataRole.UserRole + 2     # Action | None, next_action column only

def inline_action(actions: Sequence[Action], row: RowView, snapshot: HubSnapshot) -> Action | None

class HubTreeModel(QAbstractItemModel):
    def __init__(self, columns: Sequence[ColumnSpec], actions: Sequence[Action] = (),
                 parent: QObject | None = None) -> None
    # default () keeps the HubTreeModel(columns) calls of the step 5 / 6 tests working

# delegate.py
class InlineButtonDelegate(QStyledItemDelegate):
    inline_clicked = Signal(str, object)          # action id, IssueKey
    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None
    def editorEvent(self, event: QEvent, model: QAbstractItemModel,
                    option: QStyleOptionViewItem, index: QModelIndex) -> bool
    @staticmethod
    def button_rect(option: QStyleOptionViewItem, label: str) -> QRect
```

## HOW

- `inline_action` is computed on demand in `data(INLINE_ACTION_ROLE)` for the
  `next_action` column of row nodes only (Qt asks only for visible cells).
  `RowView.inline_action` is not used.
- The window (step 9) passes `actions.ACTIONS` (module list, read at build time) and
  sets the delegate on the Next Action column only (`setItemDelegateForColumn`).
- `paint`: base paint (text, colours) with the cell rect narrowed by the button width,
  then a `QStyleOptionButton` (`text = action.label`, `rect = button_rect`) drawn with
  `style.drawControl(QStyle.ControlElement.CE_PushButton, ...)`. No widget per row.
- `button_rect`: right-aligned in the cell, width = text advance + 16 px, height =
  cell height − 2.
- `editorEvent`: on `MouseButtonRelease` inside `button_rect` → emit
  `inline_clicked(action.id, index.data(KEY_ROLE))` and return `True`; else defer to base.

## ALGORITHM

```
inline_action(actions, row, snapshot):
    candidates = [a for a in applicable_actions(actions, row=row, repo=None,
                  snapshot=snapshot, scope="row") if a.inline]
    return min(candidates, key=lambda a: a.order, default=None)
```

## DATA

- `INLINE_ACTION_ROLE` → `Action | None`.

## Tests (write first, `hub_ui_integration`)

- `inline_action`: two applicable inline row actions (orders 20 and 10) and one
  non-inline (order 5) → the order-10 one; a non-applying inline action is ignored;
  none → `None`; global inline actions are ignored.
- Model: `data(next_action index, INLINE_ACTION_ROLE)` returns that action; other
  columns `None`.
- Delegate in a `QTreeView` (offscreen, shown via `qtbot`): rendering a grabbed pixmap
  of the view does not raise; a `QMouseEvent` release built at the centre of
  `button_rect(option, label)` passed to `editorEvent` emits `inline_clicked` with
  `(action.id, row.key)` (`qtbot.waitSignal`); a release outside the button emits
  nothing.
