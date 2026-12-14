# Step 5 — ▸/▾ triangles: `BranchArrowStyle`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`:
a `QProxyStyle` on the tree that draws a font-sized filled triangle for every
node with children and nothing for leaves. Tests first. One commit.

## WHERE
- `src/mcp_coder/hub/ui/branch_style.py` (new; pattern: `FilterHeaderStyle`
  in `hub/ui/filter_header.py`)
- `src/mcp_coder/hub/ui/main_window.py` — `_setup_tree`
- `tests/hub/ui/test_branch_style.py` (new; marker `hub_ui_integration`)

## WHAT
```python
def triangle(rect: QRectF, font_height: int, is_open: bool) -> QPolygonF:
    """Return a ▾ (open) or ▸ triangle centred in ``rect``, sized from the font, clamped to ``rect``."""

class BranchArrowStyle(QProxyStyle):
    """Fusion with ▸/▾ branch indicators sized to the font."""
    def __init__(self) -> None: super().__init__("Fusion")  # named base: see FilterHeaderStyle
    def drawPrimitive(self, element, option, painter, widget=None) -> None: ...
```

## HOW
`_setup_tree`, after `setTreePosition`:
```python
style = BranchArrowStyle()
style.setParent(tree)  # keeps it alive
tree.setStyle(style)
```
The header keeps the style `filter_header.install` sets on it later.

## ALGORITHM
```
drawPrimitive: if element != PE_IndicatorBranch: super(); return
    if not option.state & State_Children: return          # leaves: no marker, no lines
    colour = palette HighlightedText if State_Selected else Text
    poly = triangle(QRectF(option.rect), option.fontMetrics.height(), bool(state & State_Open))
    painter.save(); Antialiasing; NoPen; setBrush(colour); drawPolygon(poly); restore()
triangle: size = min(font_height * 0.6, rect.width() - 2, rect.height() - 2), at least 0
    ▸: box size*0.6 wide × size high; ▾: size wide × size*0.6 high; centred on rect.center()
```

## DATA
`QPolygonF` of 3 points; ▸ apex points right, ▾ apex points down.

## Tests (write first)
- `triangle`: closed → apex x greater than the other two (points right); open
  → apex y greater (points down); bounding rect inside `rect` and centred;
  grows with `font_height`; a tiny `rect` clamps the size.
- Painting: `QImage` filled white, `QPainter`, `QStyleOption` initialised with
  `initFrom(QTreeView())`, rect = image rect, state `State_Children` → some
  pixel is not white; without `State_Children` → all pixels white.
  These two alone also pass under plain Fusion, so add: paint with
  `State_Children` twice, once with a small and once with a large option font
  (`option.fontMetrics = QFontMetrics(font)`, rect large enough not to clamp);
  the bounding box of non-white pixels is larger with the large font, and
  larger than Fusion's 4×8 px arrow. This checks that `drawPrimitive` passes
  the font height to `triangle`.
- Window: `window.tree.style()` is a `BranchArrowStyle`,
  `baseStyle().name().lower() == "fusion"`; `window.tree.header().style()` is
  still a `FilterHeaderStyle`.
