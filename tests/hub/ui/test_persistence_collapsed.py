"""The ``collapsed`` key of ``hub.json`` loads into a set of tree node keys."""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

from mcp_coder.hub.ui.persistence import (  # noqa: E402
    COLLAPSED_KEY,
    load_collapsed,
)


def test_key_name() -> None:
    assert COLLAPSED_KEY == "collapsed"


@pytest.mark.parametrize("value", [None, {"o/r": 7}, "o/r", 7])
def test_not_a_list_loads_empty(value: Any) -> None:
    assert load_collapsed(value) == set()


def test_valid_pairs_load_including_sentinels() -> None:
    value = [["owner/repo", 7], ["", 0], ["", -1], ["label:bug", 0]]

    assert load_collapsed(value) == {
        ("owner/repo", 7),
        ("", 0),
        ("", -1),
        ("label:bug", 0),
    }


def test_tuple_entries_are_accepted() -> None:
    assert load_collapsed((("o/r", 1), ("", 0))) == {("o/r", 1), ("", 0)}


@pytest.mark.parametrize(
    "bad",
    [
        ["o/r"],
        ["o/r", 1, 2],
        [3, 1],
        ["o/r", True],
        ["o/r", 1.0],
        ["o/r", "1"],
        "o/r",
        {"o/r": 1},
        None,
    ],
)
def test_malformed_entry_is_skipped_neighbours_kept(bad: Any) -> None:
    value = [["a/b", 1], bad, ["c/d", 2]]

    assert load_collapsed(value) == {("a/b", 1), ("c/d", 2)}
