"""Tests for the ``status-`` prefix rule in config.label_config."""

from __future__ import annotations

import pytest

from mcp_coder.config.label_config import (
    is_status_label,
    non_status_labels,
    status_labels,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("status-01:created", True),
        ("status-99f:merge-failed", True),
        ("my-status-label", False),
        ("Status-01", False),
        ("bug", False),
        ("", False),
    ],
)
def test_is_status_label_by_prefix(name: str, expected: bool) -> None:
    assert is_status_label(name) is expected


def test_status_labels_keeps_only_status_labels_in_order() -> None:
    names = ["bug", "status-07:code-review", "docs", "status-06:implementing"]
    assert status_labels(names) == ["status-07:code-review", "status-06:implementing"]


def test_status_labels_accepts_any_iterable() -> None:
    assert status_labels(iter(("status-01:created", "Status-01"))) == [
        "status-01:created"
    ]


def test_status_labels_empty() -> None:
    assert status_labels([]) == []


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        ([], ()),
        (["status-01:created"], ()),
        (["bug", "status-01:created", "docs"], ("bug", "docs")),
        (["docs", "Bug", "status-04:plan-review", "status-06:x"], ("docs", "Bug")),
        (["my-status-label"], ("my-status-label",)),
    ],
)
def test_non_status_labels_drops_status_labels_keeping_order(
    names: list[str], expected: tuple[str, ...]
) -> None:
    assert non_status_labels(names) == expected
