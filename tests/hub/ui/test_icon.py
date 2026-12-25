"""App and tray icon: sizes, square, border, mark and badge pixels."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.model import Attention

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

_SIZES = (16, 20, 24, 32, 36, 48, 256)


def _image(size: int) -> Any:
    from mcp_coder.hub.ui.icon import app_pixmap

    pixmap = app_pixmap(size)
    assert (pixmap.width(), pixmap.height()) == (size, size)
    return pixmap.toImage()


def _name(image: Any, x: int, y: int) -> str:
    return str(image.pixelColor(x, y).name())


def test_app_sizes_are_the_drawn_sizes() -> None:
    from mcp_coder.hub.ui.icon import APP_SIZES, MARKS

    assert APP_SIZES == _SIZES
    assert sorted(MARKS) == sorted(_SIZES)


def test_app_icon_holds_every_size(qapp: Any) -> None:
    from mcp_coder.hub.ui.icon import app_icon

    assert qapp is not None
    sizes = [(s.width(), s.height()) for s in app_icon().availableSizes()]
    assert sorted(sizes) == [(s, s) for s in _SIZES]


@pytest.mark.parametrize("size", _SIZES)
def test_square_corner_border_and_inside(qapp: Any, size: int) -> None:
    from mcp_coder.hub.ui.icon import BORDER, MARKS, SQUARE

    assert qapp is not None
    image = _image(size)
    assert image.pixelColor(0, 0).alpha() < 64
    assert _name(image, size // 2, 0) == BORDER

    mark = MARKS[size]
    border = max(1, round(size / 32))
    i_right = mark.a[0] + mark.a[2] + mark.gap + mark.stem
    cursor_right = mark.cursor[0] + mark.cursor[1]
    x = (max(i_right, cursor_right) + size - border) // 2
    assert _name(image, x, size // 2) == SQUARE


@pytest.mark.parametrize("size", _SIZES)
def test_cursor_is_green(qapp: Any, size: int) -> None:
    from mcp_coder.hub.ui.icon import APP_CURSOR, MARKS

    assert qapp is not None
    mark = MARKS[size]
    cx, cw, ch = mark.cursor
    bottom = mark.gt[1] + mark.gt[3]
    assert _name(_image(size), cx + cw // 2, bottom - ch + ch // 2) == APP_CURSOR


@pytest.mark.parametrize("size", _SIZES)
def test_a_stem_and_i_are_white(qapp: Any, size: int) -> None:
    from mcp_coder.hub.ui.icon import APP_MARK, MARKS

    assert qapp is not None
    image = _image(size)
    mark = MARKS[size]
    ax, ay, aw, ah = mark.a
    i_x = ax + aw + mark.gap
    assert _name(image, i_x + mark.stem // 2, ay + ah // 2) == APP_MARK
    if ah < 18:
        assert _name(image, ax + mark.stem // 2, ay + ah - 1) == APP_MARK


# ---------------------------------------------------------------- tray icon

_TRAY_SIZES = (16, 20, 24, 32, 36)
_BADGE_HEIGHTS = {16: 7, 20: 8, 24: 11, 32: 13, 36: 15}


def _tray_image(level: Attention, count: int, size: int) -> Any:
    from mcp_coder.hub.ui.icon import tray_pixmap

    pixmap = tray_pixmap(level, count, size)
    assert (pixmap.width(), pixmap.height()) == (size, size)
    return pixmap.toImage()


def _dot_centre(size: int) -> tuple[int, int]:
    d = round(size * 0.4)
    return (size - d // 2 - 1, size - d // 2 - 1)


def _badge_row(size: int) -> int:
    """Row through the middle of the number badge."""
    return size - _BADGE_HEIGHTS[size] // 2 - 1


def _badge_left(image: Any, size: int, colour: str) -> int:
    """Leftmost x of ``colour`` on the badge's middle row."""
    y = _badge_row(size)
    xs = [x for x in range(size) if _name(image, x, y) == colour]
    assert xs
    return min(xs)


def _badge_names(image: Any, size: int) -> set[str]:
    """Opaque colours inside the badge's bounding box (the bottom-right region).

    Transparent pixels outside the rounded square would read as ``#000000``.
    """
    h = _BADGE_HEIGHTS[size]
    return {
        _name(image, x, y)
        for x in range(size // 2, size)
        for y in range(size - h, size)
        if image.pixelColor(x, y).alpha() == 255
    }


@pytest.mark.parametrize(
    ("level", "count", "size", "text"),
    [
        (Attention.RED, 5, 16, "5"),
        (Attention.RED, 10, 24, "9+"),
        (Attention.RED, 10, 32, "10"),
        (Attention.DARK_RED, 100, 36, "99+"),
        (Attention.DARK_RED, 99, 36, "99"),
        (Attention.RED, 9, 20, "9"),
        (Attention.RED, 0, 32, None),
        (Attention.YELLOW, 7, 32, None),
        (Attention.NONE, 7, 32, None),
    ],
)
def test_badge_text(level: Attention, count: int, size: int, text: str | None) -> None:
    from mcp_coder.hub.ui.icon import badge_text

    assert badge_text(level, count, size) == text


def test_tray_sizes() -> None:
    from mcp_coder.hub.ui.icon import MARKS, TRAY_SIZES

    assert TRAY_SIZES == _TRAY_SIZES
    assert set(TRAY_SIZES) <= set(MARKS)


def test_tray_icon_holds_every_size(qapp: Any) -> None:
    from mcp_coder.hub.ui.icon import tray_icon

    assert qapp is not None
    sizes = [
        (s.width(), s.height()) for s in tray_icon(Attention.RED, 3).availableSizes()
    ]
    assert sorted(sizes) == [(s, s) for s in _TRAY_SIZES]


@pytest.mark.parametrize("size", [24, 32])
@pytest.mark.parametrize("count", [0, 7])
def test_none_shows_the_grey_cursor_and_no_badge(
    qapp: Any, size: int, count: int
) -> None:
    from mcp_coder.hub.ui.icon import DARK_RED, MARKS, RED, TRAY_MARK, YELLOW

    assert qapp is not None
    image = _tray_image(Attention.NONE, count, size)
    mark = MARKS[size]
    cx, cw, ch = mark.cursor
    bottom = mark.gt[1] + mark.gt[3]
    assert _name(image, cx + cw // 2, bottom - ch + ch // 2) == TRAY_MARK
    assert not _badge_names(image, size) & {YELLOW, RED, DARK_RED}


@pytest.mark.parametrize("size", [24, 32])
@pytest.mark.parametrize("count", [0, 7])
def test_yellow_shows_a_dot(qapp: Any, size: int, count: int) -> None:
    from mcp_coder.hub.ui.icon import MARKS, TRAY_MARK, YELLOW

    assert qapp is not None
    image = _tray_image(Attention.YELLOW, count, size)
    assert _name(image, *_dot_centre(size)) == YELLOW
    assert "#000000" not in _badge_names(image, size)
    mark = MARKS[size]
    cx, cw, ch = mark.cursor
    bottom = mark.gt[1] + mark.gt[3]
    assert _name(image, cx + cw // 2, bottom - ch + ch // 2) != TRAY_MARK


@pytest.mark.parametrize("size", [24, 32])
@pytest.mark.parametrize("level", [Attention.RED, Attention.DARK_RED])
def test_red_without_count_shows_a_dot(qapp: Any, size: int, level: Attention) -> None:
    from mcp_coder.hub.ui.icon import BADGE_COLOURS

    assert qapp is not None
    image = _tray_image(level, 0, size)
    fill, ink = BADGE_COLOURS[level]
    assert _name(image, *_dot_centre(size)) == fill
    assert ink not in _badge_names(image, size)


@pytest.mark.parametrize("size", [24, 32])
@pytest.mark.parametrize(
    ("level", "fill", "ink"),
    [
        (Attention.RED, "#ff5f56", "#000000"),
        (Attention.DARK_RED, "#9b0000", "#ffffff"),
    ],
)
def test_red_with_count_shows_a_number(
    qapp: Any, size: int, level: Attention, fill: str, ink: str
) -> None:
    from mcp_coder.hub.ui.icon import BADGE_COLOURS

    assert qapp is not None
    assert BADGE_COLOURS[level] == (fill, ink)
    image = _tray_image(level, 3, size)
    assert _name(image, size - 2, _badge_row(size)) == fill
    assert ink in _badge_names(image, size)


@pytest.mark.parametrize(("size", "count"), [(24, 10), (32, 100)])
def test_capped_counts_draw_wider_badges(qapp: Any, size: int, count: int) -> None:
    from mcp_coder.hub.ui.icon import RED

    assert qapp is not None
    single = _badge_left(_tray_image(Attention.RED, 5, size), size, RED)
    capped = _badge_left(_tray_image(Attention.RED, count, size), size, RED)
    assert capped < single


@pytest.mark.parametrize("size", _TRAY_SIZES)
@pytest.mark.parametrize("count", [1, 10, 100])
def test_every_size_draws_a_red_badge(qapp: Any, size: int, count: int) -> None:
    from mcp_coder.hub.ui.icon import RED

    assert qapp is not None
    image = _tray_image(Attention.RED, count, size)
    assert _name(image, size - 1, _badge_row(size)) == RED
    assert "#000000" in _badge_names(image, size)
