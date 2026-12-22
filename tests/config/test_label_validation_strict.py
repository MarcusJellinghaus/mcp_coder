"""Tests for the shape rules of config.label_config: ValueError, never KeyError."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from mcp_coder.config.label_config import (
    catalogue_from_config,
    get_labels_config_path,
    load_labels_config,
    validate_labels_config,
)
from tests.label_data import minimal_labels_config


def _drop_category(config: dict[str, Any]) -> None:
    del config["workflow_labels"][1]["category"]


def _unknown_category(config: dict[str, Any]) -> None:
    config["workflow_labels"][1]["category"] = "robot"


def _int_name(config: dict[str, Any]) -> None:
    config["workflow_labels"][1]["name"] = 2


def _str_failure(config: dict[str, Any]) -> None:
    config["workflow_labels"][1]["failure"] = "yes"


def _list_promotes_to(config: dict[str, Any]) -> None:
    config["workflow_labels"][0]["promotes_to"] = ["status-02:awaiting-planning"]


def _list_promotes_to_when_blocked(config: dict[str, Any]) -> None:
    config["workflow_labels"][0]["promotes_to"] = "status-02:awaiting-planning"
    config["workflow_labels"][0]["promotes_to_when_blocked"] = [
        "status-02:awaiting-planning"
    ]


def _duplicate_name(config: dict[str, Any]) -> None:
    config["workflow_labels"][2]["name"] = "status-02:awaiting-planning"


def _duplicate_internal_id(config: dict[str, Any]) -> None:
    config["workflow_labels"][2]["internal_id"] = "awaiting_planning"


def _commands_not_a_list(config: dict[str, Any]) -> None:
    config["workflow_labels"][0]["vscodeclaude"]["commands"] = "/issue_analyse"


def _ignore_entry_not_a_dict(config: dict[str, Any]) -> None:
    config["ignore_labels"].append("blocked")


@pytest.mark.parametrize(
    ("breakage", "message"),
    [
        (_drop_category, "Label 'awaiting_planning' is missing: category"),
        (_unknown_category, "Label 'awaiting_planning': category 'robot' must be"),
        (_int_name, "Label 'awaiting_planning': name must be a string"),
        (_str_failure, "Label 'awaiting_planning': failure must be true or false"),
        (_list_promotes_to, "Label 'created': promotes_to must be a string"),
        (
            _list_promotes_to_when_blocked,
            "Label 'created': promotes_to_when_blocked must be a string",
        ),
        (_duplicate_name, "Duplicate label name 'status-02:awaiting-planning'"),
        (_duplicate_internal_id, "Duplicate label internal_id 'awaiting_planning'"),
        (
            _commands_not_a_list,
            "Label 'created': vscodeclaude.commands must be a list of strings",
        ),
        (_ignore_entry_not_a_dict, "Ignore label at index 1 must be an object"),
    ],
    ids=[
        "missing-category",
        "unknown-category",
        "non-str-name",
        "non-bool-failure",
        "list-promotes-to",
        "list-promotes-to-when-blocked",
        "duplicate-name",
        "duplicate-internal-id",
        "commands-not-a-list",
        "ignore-entry-not-a-dict",
    ],
)
def test_broken_rule_raises_value_error(
    breakage: Callable[[dict[str, Any]], None], message: str
) -> None:
    config = minimal_labels_config()
    breakage(config)
    with pytest.raises(ValueError, match=message):
        validate_labels_config(config)
    with pytest.raises(ValueError, match=message):
        catalogue_from_config(config)


def test_label_without_ids_named_by_index() -> None:
    config = minimal_labels_config()
    del config["workflow_labels"][1]["internal_id"]
    del config["workflow_labels"][1]["name"]
    with pytest.raises(ValueError, match="Label at index 1 is missing: internal_id"):
        validate_labels_config(config)


def test_minimal_config_passes() -> None:
    validate_labels_config(minimal_labels_config())


def test_shipped_file_passes() -> None:
    validate_labels_config(load_labels_config(get_labels_config_path()))
