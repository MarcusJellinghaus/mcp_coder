"""Tests for the Turn column."""

from __future__ import annotations

import re

import pytest

from mcp_coder.hub.core.assess.next_action import (
    TURN_BOT,
    TURN_BOT_WAIT,
    TURN_CELL,
    TURN_DONE,
    TURN_HOLD,
    TURN_ME,
    TURN_OTHERS,
)
from mcp_coder.hub.core.columns.basic import NEXT_ACTION_PARTS
from mcp_coder.hub.core.columns.turn import TURN_COLUMN, TURN_MEANINGS, TURN_ORDER
from mcp_coder.hub.core.model import CellMap, RowView
from tests.hub.builders import make_row

_GLYPHS = (TURN_ME, TURN_OTHERS, TURN_BOT_WAIT, TURN_BOT, TURN_HOLD, TURN_DONE)


def _row(turn: str | None, number: int = 1) -> RowView:
    values = {TURN_CELL.name: turn} if turn is not None else {}
    return make_row(key=("owner/repo", number), cells=CellMap(values))


def test_spec_fields() -> None:
    assert TURN_COLUMN.id == "turn"
    assert TURN_COLUMN.header == "Turn"
    assert TURN_COLUMN.order == 48
    assert TURN_COLUMN.default_visible
    assert TURN_COLUMN.parts == NEXT_ACTION_PARTS


def test_order_and_meanings_cover_every_glyph() -> None:
    assert TURN_ORDER == _GLYPHS
    assert set(TURN_MEANINGS) == set(_GLYPHS)


@pytest.mark.parametrize("glyph", _GLYPHS)
def test_row_with_turn(glyph: str) -> None:
    row = _row(glyph)
    assert TURN_COLUMN.text(row) == glyph
    assert TURN_COLUMN.tooltip(row) == TURN_MEANINGS[glyph]
    assert TURN_COLUMN.filter_values is not None
    assert tuple(TURN_COLUMN.filter_values(row)) == (glyph,)
    assert TURN_COLUMN.background(row) is None


def test_row_without_turn() -> None:
    row = _row(None)
    assert TURN_COLUMN.text(row) == ""
    assert TURN_COLUMN.tooltip(row) is None
    assert TURN_COLUMN.filter_values is not None
    assert tuple(TURN_COLUMN.filter_values(row)) == ("",)


def test_sort_follows_turn_order_then_empty() -> None:
    empty = _row(None, number=99)
    rows = [empty, *(_row(g, number=i) for i, g in enumerate(reversed(_GLYPHS)))]
    ordered = sorted(rows, key=TURN_COLUMN.sort_key)
    assert [TURN_COLUMN.text(row) for row in ordered] == [*TURN_ORDER, ""]


@pytest.mark.parametrize("glyph", _GLYPHS)
def test_meaning_free_of_forbidden_characters(glyph: str) -> None:
    meaning = TURN_MEANINGS[glyph]
    for forbidden in ("—", "!", "?", "✓", "✗", *_GLYPHS):
        assert forbidden not in meaning
    assert re.search(r"#\d", meaning) is None
