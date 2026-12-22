"""Tests for the ``hub_labels`` section of labels.json: validation and accessor."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    HubLabel,
    catalogue_from_config,
    get_labels_config_path,
    load_label_catalogue,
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
    catalogue = load_label_catalogue()
    assert catalogue.favourite_labels == frozenset({"pinned"})
    (entry,) = catalogue.hub_labels
    assert entry.name == "pinned"
    assert entry.pinned is True
    assert entry.description == _PINNED_DESCRIPTION


def test_missing_hub_labels_is_valid() -> None:
    catalogue = catalogue_from_config(_config(None))
    assert catalogue.hub_labels == ()
    assert catalogue.favourite_labels == frozenset()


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


def test_hub_labels_in_file_order_and_favourites_only_pinned() -> None:
    config = _config(
        [
            {"name": "Star", "color": "fbca04", "description": "d", "pinned": True},
            {"name": "marker", "color": "fbca04", "description": "d"},
            {"name": "off", "color": "fbca04", "description": "d", "pinned": False},
            {"name": "Pin", "color": "fbca04", "description": "d", "pinned": True},
        ]
    )
    catalogue = catalogue_from_config(config)
    assert [h.name for h in catalogue.hub_labels] == ["Star", "marker", "off", "Pin"]
    assert [h.name for h in catalogue.hub_labels if h.pinned] == ["Star", "Pin"]
    assert catalogue.favourite_labels == frozenset({"star", "pin"})


def test_favourite_flag_does_not_pin() -> None:
    config: dict[str, Any] = _config(
        [{"name": "old", "color": "fbca04", "description": "d", "favourite": True}]
    )
    catalogue = catalogue_from_config(config)
    assert catalogue.hub_labels == (HubLabel("old", "fbca04", "d"),)
    assert catalogue.favourite_labels == frozenset()
