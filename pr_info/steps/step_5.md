# Step 5 — Pure layout `layout_chart` / `item_at`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only. It reads the
`ChartPayload` of step 3. Write the tests first. Qt-free: plain floats, no PySide6. One commit.

## WHERE

- New `src/mcp_coder/hub/core/chart_layout.py`
- New `tests/hub/core/test_chart_layout.py`

## WHAT

```python
BAR_FRACTION = 0.8
"""Share of a step column a bar fills; the rest leaves room for arrow elbows."""

@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

@dataclass(frozen=True)
class ChartMetrics:
    row_height: float
    step_width: float
    label_width: float      # left column width, indentation included
    header_height: float    # the "Step N" header row
    indent: float           # per sub-issue depth

@dataclass(frozen=True)
class ItemBox:
    key: IssueKey
    label: Rect             # x shifted by depth * indent
    bar: Rect | None        # None: parent without a span
    summary: bool           # parent bar

@dataclass(frozen=True)
class Arrow:
    points: tuple[tuple[float, float], ...]   # polyline, last point = arrow head
    dashed: bool

@dataclass(frozen=True)
class ChartLayout:
    width: float
    height: float
    steps: tuple[Rect, ...]     # header cell per step column
    boxes: tuple[ItemBox, ...]  # payload.items order
    arrows: tuple[Arrow, ...]   # one per payload.edges entry with two bars

def layout_chart(payload: ChartPayload, metrics: ChartMetrics) -> ChartLayout: ...
def item_at(layout: ChartLayout, x: float, y: float) -> IssueKey | None: ...
def colour_role(item: ChartItem) -> str: ...   # "summary" | "critical" | "slack" | "neutral"
```

## HOW

- Row `i` (payload order) at `y = header_height + i * row_height`.
- Bar of step `s` .. `last_step`: `x = label_width + (s - 1) * step_width`,
  `w = (last_step - s) * step_width + step_width * BAR_FRACTION`; node bars full row height minus a
  small margin, summary bars thinner (half height, centred).
- Arrow from the blocker bar's right-middle to the blocked bar's left-middle with one elbow:
  `[(x1, y1), (xm, y1), (xm, y2), (x2, y2)]`, `xm = x1 + step_width * (1 - BAR_FRACTION) / 2`.
  An edge whose end has no bar gets no arrow; it is not lost: step 3 lists it in `payload.unplaced`,
  which the window's notes show (step 6). Cycle edges are not in `payload.edges`, so never drawn.
- `colour_role(item)`: `"summary"` for a parent, else `"critical"` (`on_critical_path`), else
  `"slack"` (`slack > 0`), else `"neutral"` (Decision 11). The canvas paints every bar with it.
- `item_at`: row from `(y - header_height) // row_height`; `None` above the rows, past the last row or
  outside `0 <= x < width`.

## ALGORITHM

```
boxes = [ItemBox(key, label rect at depth, bar rect if step else None, is_parent) for row i]
bar_of = {box.key: box.bar for box in boxes if box.bar}
arrows = [elbow(bar_of[e.blocker], bar_of[e.blocked], e.dashed) for e in edges if both have bars]
width = label_width + payload.steps * step_width; height = header_height + len(items) * row_height
```

## DATA

`ChartLayout` (frozen); `item_at` → `IssueKey | None`; `colour_role` → a `COLOURS` role name (step 6).

## Tests (write first)

Build payloads with `chart_payload` (step 3) or construct `ChartPayload` directly:

- bar x of step 1 is `label_width`; step 3 is `label_width + 2 * step_width`; row y follows the order.
- summary bar spans from its first to its last step; a parent without a span has `bar is None`.
- label x grows by `indent` per depth.
- one arrow per drawable edge (an issue that blocks three gets three arrows); arrow starts at the
  blocker bar's right edge and ends at the blocked bar's left edge; dashed flag carried over.
- a cycle group produces no arrow between the cycle members.
- an edge from a parent without a span (`bar is None`) produces no arrow, and the payload's
  `unplaced` names it (`"#epic blocks #node"`).
- `colour_role`, parametrized: parent → `"summary"`; on the critical path → `"critical"`; slack > 0
  → `"slack"`; slack 0 off a critical path (independent issue / cycle-only group) → `"neutral"`.
- `item_at` hits the second row's key inside its band, `None` in the header and below the last row.
- width / height follow `steps` and item count.
