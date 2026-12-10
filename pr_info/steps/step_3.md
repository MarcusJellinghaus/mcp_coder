# Step 3 — Header: Fusion base style and column separators

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly. Write the tests first, then the code. Run mypy, ruff and `tests/hub/ui/test_filter_header.py` with `markers=["hub_ui_integration"]`. Format, then make exactly one commit.

## WHERE

- `src/mcp_coder/hub/ui/filter_header.py`
- Tests: `tests/hub/ui/test_filter_header.py`

## WHAT

```python
SEPARATOR_INSET = 4
"""Gap in pixels between a header separator and the section's top / bottom edge."""

class FilterHeaderStyle(QProxyStyle):
    def __init__(self, columns, on_click) -> None:  # super().__init__("Fusion")
    def drawControl(self, element, option, painter, widget=None) -> None:  # + CE_HeaderSection branch
    @staticmethod
    def _draw_separator(painter: QPainter, option: QStyleOptionHeader) -> None: ...
```

Add `SEPARATOR_INSET` to `__all__`.

## HOW

- `super().__init__("Fusion")`. Replace the comment "Never QProxyStyle(app.style())…" by: the base is named explicitly because a base-less `QProxyStyle` resolves to the desktop style (`windowsvista`) and never follows the app's Fusion; a named base is the proxy's own style, so no ownership issue.
- `drawControl`: a new first branch for `QStyle.ControlElement.CE_HeaderSection` with a `QStyleOptionHeader`; the existing `CE_HeaderLabel` code stays unchanged.
- The last visible section is detected from `option.position` (`QStyleOptionHeader.SectionPosition.End` / `.OnlyOneSection`), not from the section index (hidden columns).
- Rows keep no vertical grid lines (no tree change).

## ALGORITHM

```
drawControl(element, option, painter, widget):
    if element == CE_HeaderSection and isinstance(option, QStyleOptionHeader):
        super().drawControl(element, option, painter, widget)
        if option.position not in (End, OnlyOneSection): self._draw_separator(painter, option)
        return
    ... existing CE_HeaderLabel logic ...
_draw_separator(painter, option):
    painter.save(); painter.setPen(option.palette.color(QPalette.ColorRole.Mid))
    x = option.rect.right(); painter.drawLine(x, rect.top() + SEPARATOR_INSET, x, rect.bottom() - SEPARATOR_INSET)
    painter.restore()
```

## DATA

No new data; `drawControl` returns `None`.

## Tests (write first, `tests/hub/ui/test_filter_header.py`)

- `FilterHeaderStyle(columns, on_click).baseStyle().name().lower() == "fusion"` (the offscreen default style is already Fusion, so assert the base directly).
- Separator drawn: paint `CE_HeaderSection` into a `QImage` (100 × 30, filled white) with a `QStyleOptionHeader` (`rect` 0,0,100,30; palette with `Mid` = `#ff00ff`; `position = Middle`) → pixel at `(99, 15)` is `#ff00ff`; pixels at `(99, 1)` and `(99, 28)` (inside the inset) are not.
- Not drawn: same with `position = End` and with `OnlyOneSection` → pixel at `(99, 15)` is not `#ff00ff`.
- The existing glyph / click / sort tests keep passing unchanged (glyph and sort indicator drawn as before).
