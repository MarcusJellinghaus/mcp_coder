# Step 6 — "!" painting and hover in `CellDelegate`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 6** from `pr_info/steps/step_6.md`.
> Write the tests first, then the code, and make all checks pass. One commit for this step.

## Goal

- Draw the "!" at the start of every Next Action cell whose `MARKER_ROLE` holds a marker.
- The cell text is offset after it, and the "!" is not part of the display text.
- The "!" is level-coloured, readable in light and dark mode and on selected rows.
- Hovering the "!" shows only its text via `QToolTip`; the rest of the cell keeps its
  `ToolTipRole` tooltip (Decisions 6, 12).

## WHERE

- `src/mcp_coder/hub/ui/delegate.py` — `paint`, new `_view_option` (extracted from
  `link_rect`), `_marker_rect`, `_marker_colour`, `_marker_drawer`, `_draw_elided` (extracted
  from `_chip_drawer`), `helpEvent`, module docstring

## WHAT

```python
_MARKER_GAP = 4
"""Space between the "!" and the cell text, in pixels."""

def _marker_of(index) -> tuple[Attention, str] | None:
    """Return the index's ``MARKER_ROLE`` value when it is a ``(level, text)`` tuple."""

def _marker_font(font: QFont) -> QFont:
    """Return ``font`` in bold: the "!" font."""

def _draw_elided(painter: QPainter, rect: QRect, opt: QStyleOptionViewItem) -> None:
    """Draw ``opt.text`` elided into ``rect`` in the cell's text colour (shared with the chip drawer)."""

def _marker_colour(opt: QStyleOptionViewItem, level: Attention) -> QColor:
    """Return the "!" colour: the selected text colour, else the level's dark or light marker."""

def _view_option(self, index) -> QStyleOptionViewItem | None:
    """Return the initialised option of ``index`` as the view lays it out; ``None`` without a view.

    Shared by ``link_rect`` and ``_marker_rect`` (extracted from ``link_rect``).
    """

def _marker_rect(self, index) -> QRect | None:
    """Return the "!" rect in viewport coordinates; ``None`` without a marker.

    Like ``link_rect``: the option comes from ``_view_option``. Laid out as
    ``_marker_drawer`` paints it: the style's text rect, its text margin, then
    the advance of ``ATTENTION_MARKER`` in the bold font.
    """

def _marker_drawer(self, level: Attention) -> DrawText:
    """Return a ``DrawText`` drawing the "!", then the elided text after it."""

def helpEvent(self, event: QHelpEvent, view: QAbstractItemView,
              option: QStyleOptionViewItem, index) -> bool:
    """Show the marker text over the "!"; elsewhere the base tooltip."""
```

## HOW

- Imports: `ATTENTION_MARKER` from `..core.notify`, `Attention` from `..core.model`,
  `ATTENTION_LEVELS` and `MARKER_ROLE` from `.tree_model`, `is_dark` from `.theme`,
  `QHelpEvent` from `QtGui`, `QToolTip` from `QtWidgets`.
- `paint`: read `marker = _marker_of(index)` first. The chip and link branches stay as they
  are, because only Next Action answers `MARKER_ROLE` and it has no chip or link. The rest:
  - Without a marker and without an inline action: `super().paint` (unchanged).
  - With an inline action: compute `cell` with the reduced rect as today.
    - With a marker, paint `cell` via `self._paint_cell(painter, cell, index, self._marker_drawer(level))`.
    - Without one, use `super().paint(painter, cell, index)`.
    - Then draw the button (unchanged).
  - With a marker and no inline action: `self._paint_cell(painter, option, index, self._marker_drawer(level))`.

  So the marker does not depend on the inline-button path. If #1809 has already removed that
  path, apply only the no-inline branch.
- `_chip_drawer`: replace its last four lines with `_draw_elided(painter, text_rect, opt)`.
  Chip output stays the same.
- `_marker_colour(opt, level)`: `_text_colour(opt)` (the palette's `HighlightedText`) when the
  cell is selected (`State_Selected`); otherwise `QColor(ATTENTION_LEVELS[level].dark_marker)`
  if `is_dark(opt.palette)`, else `QColor(.marker)`. `_marker_drawer` sets its pen from it.
- `_view_option(index)`: the option setup now in `link_rect` (`initFrom(view)`,
  `visualRect`, `view.font()`, `widget`, `initStyleOption`), returning `None` without a view
  or for an invalid index. `link_rect` calls it; its output stays the same.
- `_marker_rect(index)` uses `_view_option(index)`, so the hit test lays out the cell as the
  view paints it. `helpEvent` calls `self._marker_rect(index)` and ignores its `option`.
- `helpEvent`: only for `QEvent.Type.ToolTip`. Call
  `QToolTip.showText(event.globalPos(), text, view.viewport(), rect)`. With the rect, the
  tooltip hides when the mouse leaves the "!". Return `True` in that case; otherwise return
  `super().helpEvent(event, view, option, index)`.

## ALGORITHM

```
_marker_rect(index):
    if _marker_of(index) is None: return None
    opt = self._view_option(index); if opt is None: return None
    text_rect = _style(opt).subElementRect(SE_ItemViewItemText, opt, opt.widget)
    width = QFontMetrics(_marker_font(opt.font)).horizontalAdvance(ATTENTION_MARKER)
    return QRect(text_rect.left() + _text_margin(opt), text_rect.top(), width, text_rect.height())

_marker_drawer(level) → draw(painter, rect, opt):
    left = rect.left() + _text_margin(opt); width = advance("!") in bold
    painter.setFont(bold); painter.setPen(_marker_colour(opt, level)); drawText(QRect(left, rect.top(), width, rect.height()), AlignVCenter, "!")
    text_left = left + width + _MARKER_GAP
    _draw_elided(painter, QRect(text_left, rect.top(), rect.right() - text_left + 1, rect.height()), opt)
```

`_paint_cell` passes the style's text rect for the view's option, and `_marker_rect` computes it
from the same option (`_view_option`), so the paint and the hit test agree.

## DATA

- `_marker_rect(index)` → `QRect` in viewport coordinates (same space as `option.rect` /
  `view.visualRect`), or `None`.
- `_marker_colour(opt, level)` → `QColor`.
- `helpEvent` → `True` when it showed the marker text, else the base result.

## Tests (write first) — `tests/hub/ui/test_attention_marker.py`

Reuse the view setup pattern of `tests/hub/ui/test_delegate.py` (`QTreeView`, `CellDelegate(view)`,
Next Action column width 240, `waitExposed`).

- `delegate._marker_rect(index)` (index only) for a dark-red row's Next Action index: not `None`. It lies inside
  `view.visualRect(index)` and starts at its left side plus the style's margin (at most ~10 px
  in). Width > 0 and smaller than the cell. For a plain row and for the Title column: `None`.
- `helpEvent` over the marker: monkeypatch `QToolTip.showText` in
  `mcp_coder.hub.ui.delegate` with a spy. Build a `QHelpEvent(QEvent.Type.ToolTip, rect.center(),
  view.viewport().mapToGlobal(rect.center()))`. The call returns `True` and the spy got the
  marker text "Dark red\n…".
- `helpEvent` over the cell's right half: the spy is not called. (The base class may still
  show the cell tooltip; assert only that the marker text was not shown.)
- Painting with a marker, with and without an inline action (`_action` + `inline_action=`),
  in a selected and an unselected row, in a light and a dark palette:
  `view.viewport().grab()` raises nothing.
- `_marker_colour`, parametrized over three cases, with a `QStyleOptionViewItem` whose
  `palette` and `state` are set in the test:
  - selected (`State_Enabled | State_Active | State_Selected`) → the palette's
    `HighlightedText`;
  - unselected, dark palette → `QColor(ATTENTION_LEVELS[level].dark_marker)`;
  - unselected, light palette → `QColor(ATTENTION_LEVELS[level].marker)`.
- Existing `tests/hub/ui/test_delegate.py` and `tests/hub/ui/test_link_cells.py` pass
  unchanged. The chip path must render as before.
