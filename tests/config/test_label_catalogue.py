"""Tests for config.label_config: catalogue from a config dict and the bundled file."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    BOT_CATEGORIES,
    HubLabel,
    VSCodeClaude,
    catalogue_from_config,
    load_label_catalogue,
)
from tests.config.bundled_labels import bundled_labels_config
from tests.label_data import minimal_labels_config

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
    assert [spec.name for spec in catalogue.ignore_labels] == ["Overview"]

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


def test_default_status_is_the_default_entry() -> None:
    config = minimal_labels_config()
    config["workflow_labels"][0]["default"] = False
    config["workflow_labels"][2]["default"] = True
    assert catalogue_from_config(config).default_status == "status-03:planning"


def test_ignore_labels_empty_without_key() -> None:
    config = minimal_labels_config()
    del config["ignore_labels"]
    assert catalogue_from_config(config).ignore_labels == ()


def test_statuses_in_file_order() -> None:
    names = [entry["name"] for entry in CONFIG["workflow_labels"]]
    assert list(catalogue_from_config(CONFIG).statuses) == names


def test_mappings_are_read_only() -> None:
    catalogue = catalogue_from_config(minimal_labels_config())
    created = catalogue.statuses["status-01:created"]
    with pytest.raises(TypeError):
        catalogue.statuses["status-99:new"] = created  # type: ignore[index]
    assert isinstance(catalogue.ignore_labels, tuple)


def test_load_label_catalogue_is_cached() -> None:
    assert load_label_catalogue() is load_label_catalogue()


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


def test_hub_labels_keep_spelling_colour_and_unpinned_entries() -> None:
    config = {
        **CONFIG,
        "hub_labels": [
            {"name": "Marker", "color": "aabbcc", "description": "No flag"},
            {
                "name": "Pinned",
                "color": "fbca04",
                "description": "Always listed",
                "pinned": True,
            },
        ],
    }
    assert catalogue_from_config(config).hub_labels == (
        HubLabel("Marker", "aabbcc", "No flag"),
        HubLabel("Pinned", "fbca04", "Always listed", pinned=True),
    )


def test_hub_labels_empty_without_key() -> None:
    assert catalogue_from_config(CONFIG).hub_labels == ()


def test_stale_timeout_minutes_read() -> None:
    config = minimal_labels_config()
    config["workflow_labels"][2]["stale_timeout_minutes"] = 30
    catalogue = catalogue_from_config(config)
    assert catalogue.statuses["status-03:planning"].stale_timeout_minutes == 30
    assert catalogue.statuses["status-01:created"].stale_timeout_minutes is None


@pytest.mark.parametrize("value", ["30", 1.5, True, None])
def test_stale_timeout_minutes_non_int_rejected(value: Any) -> None:
    config = minimal_labels_config()
    config["workflow_labels"][2]["stale_timeout_minutes"] = value
    with pytest.raises(
        ValueError, match=r"Label 'planning': stale_timeout_minutes must be an int"
    ):
        catalogue_from_config(config)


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


def _flag_config(**extra: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "internal_id": "implementing_failed",
        "name": "status-06f:implementing-failed",
        "color": "ef4444",
        "description": "Implementation failed",
        "category": "human_action",
        **extra,
    }
    config = minimal_labels_config()
    config["workflow_labels"].append(entry)
    return config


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


def _block(**extra: Any) -> dict[str, Any]:
    return {"emoji": "🔧", "display_name": "FIX", "stage_short": "fix", **extra}


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({}, False),
        ({"vscodeclaude": _block()}, False),
        ({"vscodeclaude": _block(commands=[])}, False),
        ({"vscodeclaude": _block(commands=["/a"])}, True),
    ],
)
def test_session_eligible_flag(extra: dict[str, Any], expected: bool) -> None:
    info = catalogue_from_config(_flag_config(**extra)).status(
        "status-06f:implementing-failed"
    )
    assert info is not None
    assert info.session_eligible is expected


def test_vscodeclaude_block_read_into_object() -> None:
    config = _flag_config(
        vscodeclaude=_block(commands=["/a", "/b"], requires_branch=True, color="red")
    )
    info = catalogue_from_config(config).status("status-06f:implementing-failed")
    assert info is not None
    assert info.vscodeclaude == VSCodeClaude(
        emoji="🔧",
        display_name="FIX",
        stage_short="fix",
        commands=("/a", "/b"),
        requires_branch=True,
    )
    assert info.commands == ("/a", "/b")


def test_vscodeclaude_block_defaults() -> None:
    info = catalogue_from_config(_flag_config(vscodeclaude=_block())).status(
        "status-06f:implementing-failed"
    )
    assert info is not None and info.vscodeclaude is not None
    assert info.vscodeclaude.commands == ()
    assert info.vscodeclaude.requires_branch is False
    assert info.commands == ()


def test_vscodeclaude_absent_is_none() -> None:
    info = catalogue_from_config(_flag_config()).status(
        "status-06f:implementing-failed"
    )
    assert info is not None
    assert info.vscodeclaude is None
    assert info.commands == ()
    assert info.session_eligible is False


def test_vscodeclaude_lookup_by_status_name() -> None:
    catalogue = catalogue_from_config(minimal_labels_config())
    block = catalogue.vscodeclaude("status-01:created")
    assert block is not None
    assert block.display_name == "ISSUE ANALYSIS"
    assert catalogue.vscodeclaude("status-02:awaiting-planning") is None
    assert catalogue.vscodeclaude("status-99:unknown") is None


@pytest.mark.parametrize(
    ("block", "message"),
    [
        pytest.param(
            {"display_name": "FIX", "stage_short": "fix"},
            "missing: vscodeclaude.emoji",
            id="missing-emoji",
        ),
        pytest.param(
            {"emoji": "🔧", "stage_short": "fix"},
            "missing: vscodeclaude.display_name",
            id="missing-display-name",
        ),
        pytest.param(
            {"emoji": "🔧", "display_name": "FIX"},
            "missing: vscodeclaude.stage_short",
            id="missing-stage-short",
        ),
        pytest.param(
            _block(emoji=1), "vscodeclaude.emoji must be a string", id="int-emoji"
        ),
        pytest.param(
            _block(requires_branch="yes"),
            "vscodeclaude.requires_branch must be true or false",
            id="str-requires-branch",
        ),
        pytest.param(
            _block(color=3), "vscodeclaude.color must be a string", id="int-color"
        ),
    ],
)
def test_vscodeclaude_block_validation(block: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        catalogue_from_config(_flag_config(vscodeclaude=block))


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
    config = _flag_config(vscodeclaude=_block(commands=["/first", "/second"]))
    info = catalogue_from_config(config).status("status-06f:implementing-failed")
    assert info is not None
    assert info.step == "/first"


_EPIC_WAIT_CONFIG: dict[str, Any] = {
    **minimal_labels_config(),
    "ignore_labels": [
        {"name": "Epic", "color": "5319e7", "description": "Epic", "epic": True},
        {"name": "wait", "color": "cccccc", "description": "Waiting"},
    ],
}


def test_ignore_labels_in_file_order() -> None:
    catalogue = catalogue_from_config(_EPIC_WAIT_CONFIG)
    assert [spec.name for spec in catalogue.ignore_labels] == ["Epic", "wait"]


@pytest.mark.parametrize("name", ["epic", "EPIC", "Epic"])
def test_ignore_label_ignores_case_and_keeps_configured_spelling(name: str) -> None:
    epic = catalogue_from_config(_EPIC_WAIT_CONFIG).ignore_label(name)
    assert epic is not None
    assert epic.name == "Epic"
    assert epic.color == "5319e7"
    assert epic.description == "Epic"
    assert epic.epic is True


def test_ignore_label_unknown_is_none() -> None:
    catalogue = catalogue_from_config(_EPIC_WAIT_CONFIG)
    assert catalogue.ignore_label("bug") is None
    wait = catalogue.ignore_label("WAIT")
    assert wait is not None
    assert wait.epic is False


def test_ignore_labels_on_keeps_issue_order_and_spelling() -> None:
    catalogue = catalogue_from_config(_EPIC_WAIT_CONFIG)
    assert catalogue.ignore_labels_on(["Wait", "bug", "EPIC"]) == ("Wait", "EPIC")
    assert catalogue.ignore_labels_on(["bug"]) == ()
    assert catalogue.ignore_labels_on([]) == ()


@pytest.mark.parametrize(
    ("issue_labels", "expected"),
    [(["bug", "epic"], True), (["EPIC"], True), (["wait"], False), ([], False)],
)
def test_has_epic_label(issue_labels: list[str], expected: bool) -> None:
    catalogue = catalogue_from_config(_EPIC_WAIT_CONFIG)
    assert catalogue.has_epic_label(issue_labels) is expected


_IGNORE_STATUS_CONFIG: dict[str, Any] = {
    **minimal_labels_config(),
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


def test_ignore_lookups_empty_without_ignore_labels() -> None:
    config = minimal_labels_config()
    del config["ignore_labels"]
    catalogue = catalogue_from_config(config)
    assert catalogue.ignore_label("blocked") is None
    assert catalogue.ignore_labels_on(["blocked"]) == ()
    assert catalogue.has_epic_label(["Epic"]) is False


def test_bundled_catalogue_flags() -> None:
    catalogue = load_label_catalogue()
    epic = catalogue.ignore_label("epic")
    assert epic is not None
    assert epic.epic is True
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
        for label in bundled_labels_config()["workflow_labels"]
        if label["name"] == "status-07:code-review"
    )
    assert code_review.commands == tuple(entry["vscodeclaude"]["commands"])
    assert code_review.commands


def test_commands_kept_in_order() -> None:
    config = _flag_config(vscodeclaude=_block(commands=["/first", "/second"]))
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


def test_by_id_returns_the_status() -> None:
    info = catalogue_from_config(CONFIG).by_id("implementing")
    assert info.name == "status-06:implementing"


def test_by_id_unknown_raises_key_error() -> None:
    with pytest.raises(KeyError, match="no_such_id"):
        catalogue_from_config(CONFIG).by_id("no_such_id")


def test_promotes_to_read_from_config() -> None:
    config = minimal_labels_config()
    config["workflow_labels"][0]["promotes_to"] = "status-02:awaiting-planning"
    config["workflow_labels"][0]["promotes_to_when_blocked"] = "status-03:planning"
    catalogue = catalogue_from_config(config)
    created = catalogue.statuses["status-01:created"]
    assert created.promotes_to == "status-02:awaiting-planning"
    assert created.promotes_to_when_blocked == "status-03:planning"
    planning = catalogue.statuses["status-03:planning"]
    assert planning.promotes_to is None
    assert planning.promotes_to_when_blocked is None


def test_bundled_catalogue_promotions_of_created() -> None:
    created = load_label_catalogue().statuses["status-01:created"]
    assert created.promotes_to == "status-02:awaiting-planning"
    assert created.promotes_to_when_blocked == "status-01b:analysed-awaiting-blocker"


def test_bundled_catalogue_by_id_pr_created() -> None:
    assert load_label_catalogue().by_id("pr_created").name == "status-10:pr-created"


def test_bot_categories() -> None:
    assert {"bot_pickup", "bot_busy"} == BOT_CATEGORIES


def test_promotions_in_file_order_with_none_blocked_target() -> None:
    config = minimal_labels_config()
    created, awaiting_planning, _ = config["workflow_labels"]
    created["promotes_to"] = "status-03:planning"
    created["promotes_to_when_blocked"] = "status-02:awaiting-planning"
    awaiting_planning["promotes_to"] = "status-01:created"
    assert catalogue_from_config(config).promotions() == (
        ("status-01:created", "status-03:planning", "status-02:awaiting-planning"),
        ("status-02:awaiting-planning", "status-01:created", None),
    )


def test_promotions_empty_without_promotes_to() -> None:
    assert catalogue_from_config(minimal_labels_config()).promotions() == ()


def test_bundled_promotions() -> None:
    awaiting_blocker = "status-01b:analysed-awaiting-blocker"
    assert load_label_catalogue().promotions() == (
        ("status-01:created", "status-02:awaiting-planning", awaiting_blocker),
        (awaiting_blocker, "status-02:awaiting-planning", awaiting_blocker),
        ("status-04:plan-review", "status-05:plan-ready", None),
        ("status-07:code-review", "status-08:ready-pr", None),
        ("status-11q:issue-your-turn", "status-02:awaiting-planning", awaiting_blocker),
    )


def _two_pickup_catalogue() -> Any:
    config = minimal_labels_config()
    config["workflow_labels"].append(
        {
            "internal_id": "plan_ready",
            "name": "status-05:plan-ready",
            "color": "6ee7b7",
            "description": "Ready to implement",
            "category": "bot_pickup",
        }
    )
    return catalogue_from_config(config)


@pytest.mark.parametrize(
    ("issue_labels", "expected"),
    [
        pytest.param([], None, id="none"),
        pytest.param(["bug"], None, id="no-status"),
        pytest.param(
            ["bug", "status-02:awaiting-planning"],
            "status-02:awaiting-planning",
            id="one",
        ),
        pytest.param(
            ["status-02:awaiting-planning", "status-05:plan-ready"], None, id="two"
        ),
        pytest.param(
            ["status-02:awaiting-planning", "status-02:awaiting-planning"],
            "status-02:awaiting-planning",
            id="same-twice",
        ),
        pytest.param(["status-03:planning"], None, id="other-category"),
        pytest.param(
            ["status-03:planning", "status-05:plan-ready"],
            "status-05:plan-ready",
            id="one-plus-other-category",
        ),
        pytest.param(["status-99:unknown"], None, id="unknown-status"),
    ],
)
def test_only_label_in(issue_labels: list[str], expected: str | None) -> None:
    catalogue = _two_pickup_catalogue()
    assert catalogue.only_label_in("bot_pickup", issue_labels) == expected
