"""Tests for hub.core.labels: catalogue from a config dict and the bundled file."""

from __future__ import annotations

from typing import Any

from mcp_coder.hub.core.labels import catalogue_from_config, load_label_catalogue

CONFIG: dict[str, Any] = {
    "workflow_labels": [
        {
            "internal_id": "created",
            "name": "status-01:created",
            "color": "10b981",
            "description": "Fresh issue",
            "category": "human_action",
            "default": True,
        },
        {
            "internal_id": "analysed_awaiting_blocker",
            "name": "status-01b:analysed-awaiting-blocker",
            "color": "34d399",
            "description": "Analysed while blocked",
            "category": "human_action",
        },
        {
            "internal_id": "implementing",
            "name": "status-06:implementing",
            "color": "a7f3d0",
            "description": "Bot implements",
            "category": "bot_busy",
        },
    ],
    "ignore_labels": [
        {"name": "Overview", "color": "000000", "description": "Not a task"},
    ],
}


def test_catalogue_from_config() -> None:
    catalogue = catalogue_from_config(CONFIG)
    assert set(catalogue.statuses) == {
        "status-01:created",
        "status-01b:analysed-awaiting-blocker",
        "status-06:implementing",
    }
    assert catalogue.default_status == "status-01:created"
    assert catalogue.ignore_labels == ("Overview",)

    created = catalogue.status("status-01:created")
    assert created is not None
    assert created.default is True
    assert created.internal_id == "created"
    assert created.category == "human_action"
    assert created.color == "10b981"
    assert created.description == "Fresh issue"

    implementing = catalogue.status("status-06:implementing")
    assert implementing is not None
    assert implementing.default is False
    assert implementing.category == "bot_busy"

    assert catalogue.status("status-99:unknown") is None


def test_short_name() -> None:
    catalogue = catalogue_from_config(CONFIG)
    shorts = {info.name: info.short for info in catalogue.statuses.values()}
    assert shorts == {
        "status-01:created": "01",
        "status-01b:analysed-awaiting-blocker": "01b",
        "status-06:implementing": "06",
    }


def test_no_default_status() -> None:
    config = {"workflow_labels": [CONFIG["workflow_labels"][2]]}
    catalogue = catalogue_from_config(config)
    assert catalogue.default_status is None
    assert catalogue.ignore_labels == ()


def test_load_bundled_catalogue() -> None:
    catalogue = load_label_catalogue()
    assert catalogue.statuses
    assert catalogue.default_status is not None
    default = catalogue.status(catalogue.default_status)
    assert default is not None
    assert default.default is True
    assert all(name.startswith("status-") for name in catalogue.statuses)
