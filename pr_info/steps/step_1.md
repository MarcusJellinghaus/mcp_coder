# Step 1: Footer tooltips show immediately

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only,
> test first. Keep the change minimal.

## WHERE

- `src/mcp_coder/hub/ui/footer.py` (`_FooterLabel`)
- `tests/hub/ui/test_footer.py`

## WHAT

```python
def enterEvent(self, event: QEnterEvent) -> None:  # _FooterLabel, Qt override
```

## HOW

- Import `QEnterEvent` from `PySide6.QtGui`, `QToolTip` from `PySide6.QtWidgets`.
- Add the same `pylint: disable=invalid-name` comment as `mousePressEvent`.
- Only footer labels change. No application style or table change.

## ALGORITHM

```
if self.toolTip():
    QToolTip.showText(event.globalPosition().toPoint(), self.toolTip(), self)
super().enterEvent(event)
```

## DATA

No new data.

## TESTS

- `tests/hub/ui/test_footer.py`: send a `QEnterEvent` to a label with `QToolTip.showText`
  monkeypatched; assert it is called with the label's tooltip. A label with an empty tooltip
  makes no call.
- Slow / integration: `tests/hub/ui/test_footer.py` (group `hub_ui_integration`).
