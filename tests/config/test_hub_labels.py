"""Tests for the ``hub_labels`` section of labels.json: validation and accessor."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    get_favourite_label_names,
    get_labels_config_path,
    load_labels_config,
    validate_labels_config,
)

_PINNED_DESCRIPTION = (
    "Listed in the hub even when not active; "
    "shown in the Pinned & starred group when it is on"
)


def _workflow_label() -> dict[str, Any]:
    return {
        "internal_id": "created",
        "name": "status-01:created",
        "color": "10b981",
        "description": "Fresh issue",
        "category": "human_action",
        "default": True,
    }


def _config(hub_labels: list[dict[str, Any]] | None) -> dict[str, Any]:
    config: dict[str, Any] = {"workflow_labels": [_workflow_label()]}
    if hub_labels is not None:
        config["hub_labels"] = hub_labels
    return config


def test_bundled_config_validates_and_lists_pinned() -> None:
    config = load_labels_config(get_labels_config_path())
    validate_labels_config(config)
    assert get_favourite_label_names(config) == ["pinned"]
    (entry,) = config["hub_labels"]
    assert entry["description"] == _PINNED_DESCRIPTION


def test_missing_hub_labels_is_valid() -> None:
    config = _config(None)
    validate_labels_config(config)
    assert get_favourite_label_names(config) == []


@pytest.mark.parametrize(
    ("hub_labels", "message"),
    [
        (
            [{"name": "x", "description": "d", "pinned": True}],
            r"Hub label 'x' is missing: color",
        ),
        (
            [{"name": "x", "color": "fbca04", "description": "d", "pinned": "yes"}],
            r"Hub label 'x' pinned must be true or false",
        ),
        (
            [{"name": "x" * 51, "color": "fbca04", "description": "d"}],
            r"Hub label .* name is 51 characters \(GitHub limit: 50\)",
        ),
        (
            [{"name": "x", "color": "fbca04", "description": "y" * 101}],
            r"Hub label 'x' description is 101 characters \(GitHub limit: 100\)",
        ),
        (
            [
                {"name": "pinned", "color": "fbca04", "description": "d"},
                {"name": "Pinned", "color": "fbca04", "description": "d"},
            ],
            r"Duplicate hub label name 'Pinned' \(case-insensitive\)",
        ),
    ],
)
def test_invalid_hub_labels_raise(
    hub_labels: list[dict[str, Any]], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        validate_labels_config(_config(hub_labels))


def test_accessor_returns_only_pinned_entries_in_file_order() -> None:
    config = _config(
        [
            {"name": "Star", "color": "fbca04", "description": "d", "pinned": True},
            {"name": "marker", "color": "fbca04", "description": "d"},
            {"name": "off", "color": "fbca04", "description": "d", "pinned": False},
            {"name": "Pin", "color": "fbca04", "description": "d", "pinned": True},
        ]
    )
    validate_labels_config(config)
    assert get_favourite_label_names(config) == ["Star", "Pin"]


def test_accessor_ignores_favourite_flag() -> None:
    config: dict[str, Any] = _config(
        [{"name": "old", "color": "fbca04", "description": "d", "favourite": True}]
    )
    assert get_favourite_label_names(config) == []
