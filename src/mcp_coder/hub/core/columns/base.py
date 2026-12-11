"""Column specs: pure functions of a ``RowView``, mapped to Qt roles by ``hub.ui``."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from ..model import RowView


@dataclass(frozen=True)
class ColumnSpec:  # pylint: disable=too-many-instance-attributes
    """One table column; ``parts`` are the part names its cells read.

    The render stage calls these once per snapshot; cell functions do not read
    ``dimmed`` (greying is the render stage's ``grey`` flag).
    """

    id: str
    header: str
    order: int
    width: int
    default_visible: bool
    parts: frozenset[str]
    text: Callable[[RowView], str]
    sort_key: Callable[[RowView], Any]
    background: Callable[[RowView], str | None]
    tooltip: Callable[[RowView], str | None]
    double_click: tuple[str, ...] = ()
    """Action ids tried in order on double-click; the first applicable runs. ``()``: none."""
    filter_values: Callable[[RowView], Sequence[str]] | None = None
    """Values a column filter matches; ``""`` = no value ("(Blanks)"). ``None``: no filter."""
    refusal: Callable[[RowView], str | None] | None = None
    """Message shown when a double-click finds no applicable action; ``None``: silent."""
    chip: Callable[[RowView], str | None] | None = None
    """``#rrggbb`` of a colour square drawn before the cell text; ``None``: no chip."""
    link: Callable[[RowView], str | None] | None = None
    """Link text inside the cell text (e.g. ``#7``); a click on it runs the first
    applicable ``double_click`` action. ``None`` (or a ``None`` result): no link."""
    first_order: Literal["asc", "desc"] = "asc"
    """Sort direction of the first click on the header."""
