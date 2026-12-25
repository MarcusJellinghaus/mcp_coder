"""App icon: sizes, square, border and mark pixels."""

from __future__ import annotations

from typing import Any

import pytest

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
