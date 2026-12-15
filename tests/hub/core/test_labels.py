"""Tests for hub.core.labels: catalogue from a config dict and the bundled file."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from mcp_coder.hub.core import labels
from mcp_coder.hub.core.labels import (
    catalogue_from_config,
    load_label_catalogue,
    non_status_labels,
)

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


def test_favourite_labels_casefolded() -> None:
    config = {
        **CONFIG,
        "hub_labels": [
            {
                "name": "Pinned",
                "color": "fbca04",
                "description": "Always listed",
                "pinned": True,
            },
            {"name": "Marker", "color": "fbca04", "description": "No flag"},
        ],
    }
    assert catalogue_from_config(config).favourite_labels == frozenset({"pinned"})


def test_favourite_labels_empty_without_hub_labels() -> None:
    assert catalogue_from_config(CONFIG).favourite_labels == frozenset()


def test_load_bundled_catalogue() -> None:
    catalogue = load_label_catalogue()
    assert catalogue.statuses
    assert catalogue.default_status is not None
    default = catalogue.status(catalogue.default_status)
    assert default is not None
    assert default.default is True
    assert all(name.startswith("status-") for name in catalogue.statuses)


def _attention_config(value: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "internal_id": "merge_failed",
        "name": "status-99f:merge-failed",
        "color": "b91c1c",
        "description": "Merge failed",
        "category": "human_action",
    }
    if value is not None:
        entry["attention"] = value
    return {"workflow_labels": [entry, CONFIG["workflow_labels"][0]]}


def test_attention_read_from_config() -> None:
    catalogue = catalogue_from_config(_attention_config("red"))
    merge_failed = catalogue.status("status-99f:merge-failed")
    created = catalogue.status("status-01:created")
    assert merge_failed is not None and created is not None
    assert merge_failed.attention == "red"
    assert created.attention is None


def test_unknown_attention_logged_once(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(labels, "_logged_attention", set())
    with caplog.at_level(logging.WARNING, logger=labels.__name__):
        first = catalogue_from_config(_attention_config("orange"))
        catalogue_from_config(_attention_config("orange"))
    info = first.status("status-99f:merge-failed")
    assert info is not None
    assert info.attention is None
    messages = [r.getMessage() for r in caplog.records if "orange" in r.getMessage()]
    assert messages == ["labels.json: unknown attention 'orange', ignored"]


def test_non_string_attention_reads_as_none(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(labels, "_logged_attention", set())
    with caplog.at_level(logging.WARNING, logger=labels.__name__):
        catalogue = catalogue_from_config(_attention_config(["red"]))
    info = catalogue.status("status-99f:merge-failed")
    assert info is not None
    assert info.attention is None
    assert "unknown attention ['red']" in caplog.text


def test_attention_without_internal_id_does_not_raise() -> None:
    config = _attention_config("red")
    del config["workflow_labels"][0]["internal_id"]
    info = catalogue_from_config(config).status("status-99f:merge-failed")
    assert info is not None
    assert info.attention == "red"


def _flag_config(**extra: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "internal_id": "implementing_failed",
        "name": "status-06f:implementing-failed",
        "color": "ef4444",
        "description": "Implementation failed",
        "category": "human_action",
        **extra,
    }
    return {"workflow_labels": [entry]}


@pytest.mark.parametrize(
    ("extra", "expected"),
    [({}, False), ({"failure": False}, False), ({"failure": True}, True)],
)
def test_failure_flag(extra: dict[str, Any], expected: bool) -> None:
    info = catalogue_from_config(_flag_config(**extra)).status(
        "status-06f:implementing-failed"
    )
    assert info is not None
    assert info.failure is expected


def test_flow_read_from_config() -> None:
    info = catalogue_from_config(_flag_config(flow=50)).status(
        "status-06f:implementing-failed"
    )
    assert info is not None
    assert info.flow == 50
    created = catalogue_from_config(CONFIG).status("status-01:created")
    assert created is not None
    assert created.flow is None


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({}, False),
        ({"vscodeclaude": {"commands": []}}, False),
        ({"vscodeclaude": {"commands": ["/a"]}}, True),
    ],
)
def test_session_eligible_flag(extra: dict[str, Any], expected: bool) -> None:
    info = catalogue_from_config(_flag_config(**extra)).status(
        "status-06f:implementing-failed"
    )
    assert info is not None
    assert info.session_eligible is expected


@pytest.mark.parametrize(
    ("name", "step"),
    [
        ("status-01:created", "/issue_analyse"),
        ("status-03:planning", "create-plan"),
        ("status-06:implementing", "implement"),
        ("status-10:pr-created", None),
    ],
)
def test_bundled_catalogue_step(name: str, step: str | None) -> None:
    info = load_label_catalogue().status(name)
    assert info is not None
    assert info.step == step


def test_step_without_commands_or_mapping_is_none() -> None:
    info = catalogue_from_config(_flag_config()).status(
        "status-06f:implementing-failed"
    )
    assert info is not None
    assert info.step is None


def test_step_is_the_first_command() -> None:
    config = _flag_config(vscodeclaude={"commands": ["/first", "/second"]})
    info = catalogue_from_config(config).status("status-06f:implementing-failed")
    assert info is not None
    assert info.step == "/first"


def test_ignore_specs_keyed_lower_case() -> None:
    config: dict[str, Any] = {
        "workflow_labels": [],
        "ignore_labels": [
            {"name": "Epic", "color": "5319e7", "description": "Epic", "epic": True},
            {"name": "wait", "color": "cccccc", "description": "Waiting"},
        ],
    }
    catalogue = catalogue_from_config(config)
    assert set(catalogue.ignore_specs) == {"epic", "wait"}
    epic = catalogue.ignore_specs["epic"]
    assert epic.name == "Epic"
    assert epic.color == "5319e7"
    assert epic.description == "Epic"
    assert epic.epic is True
    assert catalogue.ignore_specs["wait"].epic is False


_IGNORE_STATUS_CONFIG: dict[str, Any] = {
    "workflow_labels": [],
    "ignore_labels": [
        {
            "name": "Overview",
            "color": "d4c5f9",
            "description": "Groups issues",
            "epic": True,
            "ignore_status": True,
        },
        {
            "name": "Epic",
            "color": "5319e7",
            "description": "Parent issue",
            "epic": True,
            "ignore_status": True,
        },
        {"name": "wait", "color": "cccccc", "description": "Waiting"},
    ],
}


def test_ignore_status_label_first_in_file_order() -> None:
    catalogue = catalogue_from_config(_IGNORE_STATUS_CONFIG)
    spec = catalogue.ignore_status_label(["bug", "Epic", "Overview"])
    assert spec is not None
    assert spec.name == "Overview"
    assert spec.color == "d4c5f9"
    assert spec.description == "Groups issues"
    assert spec.ignore_status is True


def test_ignore_status_label_keeps_the_name_as_written() -> None:
    catalogue = catalogue_from_config(_IGNORE_STATUS_CONFIG)
    spec = catalogue.ignore_status_label(["epic"])
    assert spec is not None
    assert spec.name == "epic"
    assert spec.color == "5319e7"


@pytest.mark.parametrize("issue_labels", [["wait"], [], ["status-01:created"]])
def test_ignore_status_label_none_without_a_flagged_label(
    issue_labels: list[str],
) -> None:
    catalogue = catalogue_from_config(_IGNORE_STATUS_CONFIG)
    assert catalogue.ignore_status_label(issue_labels) is None


def test_ignore_specs_empty_without_ignore_labels() -> None:
    catalogue = catalogue_from_config({"workflow_labels": []})
    assert not catalogue.ignore_specs


def test_bundled_catalogue_flags() -> None:
    catalogue = load_label_catalogue()
    assert catalogue.ignore_specs["epic"].epic is True
    assert catalogue.ignore_specs["overview"].epic is True
    merged = catalogue.status("status-99:merged")
    assert merged is not None
    assert merged.session_eligible is False
    assert merged.failure is False
    merge_failed = catalogue.status("status-99f:merge-failed")
    assert merge_failed is not None
    assert merge_failed.failure is True


def test_bundled_catalogue_follow_up_and_commands() -> None:
    catalogue = load_label_catalogue()
    pr_created = catalogue.status("status-10:pr-created")
    code_review = catalogue.status("status-07:code-review")
    assert pr_created is not None and code_review is not None
    assert pr_created.bots_follow_up is True
    assert pr_created.commands == ()
    assert code_review.bots_follow_up is False
    entry = next(
        label
        for label in load_labels_config(get_labels_config_path())["workflow_labels"]
        if label["name"] == "status-07:code-review"
    )
    assert code_review.commands == tuple(entry["vscodeclaude"]["commands"])
    assert code_review.commands


def test_commands_kept_in_order() -> None:
    config = _flag_config(vscodeclaude={"commands": ["/first", "/second"]})
    info = catalogue_from_config(config).status("status-06f:implementing-failed")
    assert info is not None
    assert info.commands == ("/first", "/second")
    assert info.bots_follow_up is False


def test_bundled_catalogue_attention() -> None:
    catalogue = load_label_catalogue()
    merge_failed = catalogue.status("status-99f:merge-failed")
    pr_created = catalogue.status("status-10:pr-created")
    merge_conflict = catalogue.status("status-71:merge-conflict")
    assert merge_failed is not None
    assert pr_created is not None
    assert merge_conflict is not None
    assert merge_failed.attention == "dark_red"
    assert pr_created.attention is None
    assert merge_conflict.attention == "yellow"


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
