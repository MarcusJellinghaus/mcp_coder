"""Dependency chart geometry: rows, bars, arrows and hit-testing in plain floats.

Qt-free, so painting and double-click share one tested layout.
"""

from __future__ import annotations

from dataclasses import dataclass

from .dependency_chart import ChartItem, ChartPayload
from .model import IssueKey

BAR_FRACTION = 0.8
"""Share of a step column a bar fills; the rest leaves room for arrow elbows."""

BAR_MARGIN = 0.15
"""Share of the row height left free above and below a node bar."""


@dataclass(frozen=True)
class Rect:
    """An axis-aligned rectangle."""

    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class ChartMetrics:
    """Grid sizes the layout is computed from."""

    row_height: float
    step_width: float
    label_width: float
    """Left column width, indentation included."""
    header_height: float
    """The ``Step N`` header row."""
    indent: float
    """Per sub-issue depth."""


@dataclass(frozen=True)
class ItemBox:
    """The label and bar of one chart row."""

    key: IssueKey
    label: Rect
    """Shifted right by ``depth * indent``."""
    bar: Rect | None
    """``None``: parent without a span."""
    summary: bool
    """Parent bar."""


@dataclass(frozen=True)
class Arrow:
    """A blocker arrow as a polyline; the last point is the arrow head."""

    points: tuple[tuple[float, float], ...]
    dashed: bool


@dataclass(frozen=True)
class ChartLayout:
    """The geometry of one chart payload."""

    width: float
    height: float
    steps: tuple[Rect, ...]
    """Header cell per step column."""
    boxes: tuple[ItemBox, ...]
    """In ``payload.items`` order."""
    arrows: tuple[Arrow, ...]
    """One per ``payload.edges`` entry whose ends both have a bar."""


def _bar(item: ChartItem, row_top: float, metrics: ChartMetrics) -> Rect | None:
    """Return the item's bar, thinner for a summary; ``None`` without a step."""
    if item.step <= 0:
        return None
    x = metrics.label_width + (item.step - 1) * metrics.step_width
    w = (item.last_step - item.step) * metrics.step_width
    w += metrics.step_width * BAR_FRACTION
    if item.is_parent:
        h = metrics.row_height / 2
        return Rect(x, row_top + metrics.row_height / 4, w, h)
    margin = metrics.row_height * BAR_MARGIN
    return Rect(x, row_top + margin, w, metrics.row_height - 2 * margin)


def _elbow(source: Rect, target: Rect, metrics: ChartMetrics, dashed: bool) -> Arrow:
    """Return the arrow from ``source``'s right-middle to ``target``'s left-middle.

    The arrow always enters the target from the left, from the gap before
    it. When the source bar ends at or after that gap (a parent's span can
    reach past the issue it blocks), the arrow leaves the source to the
    right, turns back along the line halfway between the two rows (outside
    both bars) and drops into the gap before the target.
    """
    gap = metrics.step_width * (1 - BAR_FRACTION) / 2
    x1, y1 = source.x + source.w, source.y + source.h / 2
    x2, y2 = target.x, target.y + target.h / 2
    xm = x1 + gap
    if xm < x2:
        return Arrow(((x1, y1), (xm, y1), (xm, y2), (x2, y2)), dashed)
    xl = x2 - gap
    yc = (y1 + y2) / 2
    return Arrow(((x1, y1), (xm, y1), (xm, yc), (xl, yc), (xl, y2), (x2, y2)), dashed)


def layout_chart(payload: ChartPayload, metrics: ChartMetrics) -> ChartLayout:
    """Return the geometry of ``payload`` on the grid of ``metrics``."""
    boxes = []
    for index, item in enumerate(payload.items):
        row_top = metrics.header_height + index * metrics.row_height
        offset = item.depth * metrics.indent
        label = Rect(offset, row_top, metrics.label_width - offset, metrics.row_height)
        boxes.append(
            ItemBox(item.key, label, _bar(item, row_top, metrics), item.is_parent)
        )
    bar_of = {box.key: box.bar for box in boxes if box.bar is not None}
    arrows = tuple(
        _elbow(bar_of[edge.blocker], bar_of[edge.blocked], metrics, edge.dashed)
        for edge in payload.edges
        if edge.blocker in bar_of and edge.blocked in bar_of
    )
    steps = tuple(
        Rect(
            metrics.label_width + index * metrics.step_width,
            0.0,
            metrics.step_width,
            metrics.header_height,
        )
        for index in range(payload.steps)
    )
    return ChartLayout(
        width=metrics.label_width + payload.steps * metrics.step_width,
        height=metrics.header_height + len(payload.items) * metrics.row_height,
        steps=steps,
        boxes=tuple(boxes),
        arrows=arrows,
    )


def item_at(layout: ChartLayout, x: float, y: float) -> IssueKey | None:
    """Return the key of the row at ``(x, y)``; ``None`` off the rows."""
    if not layout.boxes or not 0 <= x < layout.width:
        return None
    header = layout.boxes[0].label.y
    row_height = layout.boxes[0].label.h
    if y < header:
        return None
    index = int((y - header) // row_height)
    if index >= len(layout.boxes):
        return None
    return layout.boxes[index].key


def colour_role(item: ChartItem) -> str:
    """Return the item's colour role: summary, critical, slack or neutral."""
    if item.is_parent:
        return "summary"
    if item.on_critical_path:
        return "critical"
    if item.slack > 0:
        return "slack"
    return "neutral"
