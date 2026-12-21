"""Tests for the content of the bundled labels.json."""

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
    validate_labels_config,
)

VALID_CATEGORIES = {"human_action", "bot_pickup", "bot_busy"}
DEPRECATED_FIELDS = {"initial_command", "followup_command", "promotable"}
REQUIRED_LABEL_KEYS = {"internal_id", "name", "color", "description", "category"}
REQUIRED_VSCODECLAUDE_KEYS = {"emoji", "display_name", "stage_short"}


def test_bundled_labels_schema_validation() -> None:
    """Validate bundled labels.json against the documented schema.

    Catches JSON syntax errors, missing required fields, deprecated fields,
    invalid categories, and vscodeclaude sub-object inconsistencies.
    """
    config = load_labels_config(get_labels_config_path())

    assert isinstance(config["workflow_labels"], list)
    assert len(config["workflow_labels"]) > 0
    assert isinstance(config.get("ignore_labels", []), list)

    seen_ids: set[str] = set()
    seen_names: set[str] = set()

    for label in config["workflow_labels"]:
        # Required keys present
        missing = REQUIRED_LABEL_KEYS - label.keys()
        assert not missing, (
            f"Label {label.get('internal_id', '???')}: missing {missing}"
        )

        # No deprecated fields
        deprecated_found = DEPRECATED_FIELDS & label.keys()
        assert not deprecated_found, (
            f"Label {label['internal_id']}: has deprecated fields {deprecated_found}"
        )

        # Category is valid
        assert label["category"] in VALID_CATEGORIES, (
            f"Label {label['internal_id']}: invalid category '{label['category']}'"
        )

        # Unique internal_id and name
        assert label["internal_id"] not in seen_ids, (
            f"Duplicate internal_id: {label['internal_id']}"
        )
        assert label["name"] not in seen_names, f"Duplicate name: {label['name']}"
        seen_ids.add(label["internal_id"])
        seen_names.add(label["name"])

        # Color is a valid 6-char hex string
        assert len(label["color"]) == 6, (
            f"Label {label['internal_id']}: color must be 6 hex chars"
        )
        int(label["color"], 16)  # raises ValueError if not hex

        # vscodeclaude block validation
        if "vscodeclaude" in label:
            vsc = label["vscodeclaude"]
            vsc_missing = REQUIRED_VSCODECLAUDE_KEYS - vsc.keys()
            assert not vsc_missing, (
                f"Label {label['internal_id']}: vscodeclaude missing {vsc_missing}"
            )
            # commands, if present, must be a list of strings
            if "commands" in vsc:
                assert isinstance(vsc["commands"], list), (
                    f"Label {label['internal_id']}: commands must be a list"
                )
                assert all(isinstance(c, str) for c in vsc["commands"]), (
                    f"Label {label['internal_id']}: all commands must be strings"
                )

        # stale_timeout_minutes, if present, must be a positive int
        if "stale_timeout_minutes" in label:
            assert isinstance(label["stale_timeout_minutes"], int), (
                f"Label {label['internal_id']}: stale_timeout_minutes must be int"
            )
            assert label["stale_timeout_minutes"] > 0, (
                f"Label {label['internal_id']}: stale_timeout_minutes must be positive"
            )


def test_pr_review_comments_label_definition() -> None:
    """status-91:pr-review-comments exists with the expected shape."""
    config = load_labels_config(get_labels_config_path())
    label = next(
        entry
        for entry in config["workflow_labels"]
        if entry["internal_id"] == "pr_review_comments"
    )
    assert label["name"] == "status-91:pr-review-comments"
    assert label["category"] == "human_action"
    assert "failure" not in label
    assert "promotes_to" not in label
    assert label["vscodeclaude"]["commands"] == ["/pr_comment_triage"]
    assert label["vscodeclaude"]["requires_branch"] is True


def test_pr_review_comments_description_mentions_alerts() -> None:
    """The status-91 description covers code-scanning alerts within the limit."""
    config = load_labels_config(get_labels_config_path())
    validate_labels_config(config)
    label = next(
        entry
        for entry in config["workflow_labels"]
        if entry["internal_id"] == "pr_review_comments"
    )
    assert "code-scanning alerts" in label["description"]


def test_analysed_awaiting_blocker_label_definition() -> None:
    """status-01b is a calm human_action label that re-runs the analysis."""
    config = load_labels_config(get_labels_config_path())
    validate_labels_config(config)
    label = next(
        entry
        for entry in config["workflow_labels"]
        if entry["internal_id"] == "analysed_awaiting_blocker"
    )
    assert label["name"] == "status-01b:analysed-awaiting-blocker"
    assert label["category"] == "human_action"
    assert "failure" not in label
    assert "attention" not in label
    assert label["vscodeclaude"]["commands"] == ["/issue_analyse_supervisor"]
    assert label["vscodeclaude"]["display_name"] == "ANALYSED, AWAITING BLOCKER"
    assert len(label["description"]) <= 100


ERROR_STATUS_IDS = [
    "planning_failed",
    "implementing_failed",
    "ci_fix_needed",
    "llm_timeout",
    "mcp_unavailable",
    "pr_creating_failed",
    "task_tracker_prep_failed",
    "no_changes_after_retries",
    "implementation_blocked",
]


@pytest.mark.parametrize("internal_id", ERROR_STATUS_IDS)
def test_error_statuses_have_vscodeclaude_commands(internal_id: str) -> None:
    """Error statuses must have commands so a Claude session launches."""
    config = load_labels_config(get_labels_config_path())
    label = next(
        entry
        for entry in config["workflow_labels"]
        if entry["internal_id"] == internal_id
    )
    assert "vscodeclaude" in label, f"{internal_id}: missing vscodeclaude block"
    assert label["vscodeclaude"].get("commands") == ["/check_branch_status"], (
        f"{internal_id}: expected commands=['/check_branch_status'], "
        f"got {label['vscodeclaude'].get('commands')}"
    )


def test_pr_created_has_no_commands() -> None:
    """status-10:pr-created intentionally has no commands."""
    config = load_labels_config(get_labels_config_path())
    label = next(
        entry
        for entry in config["workflow_labels"]
        if entry["internal_id"] == "pr_created"
    )
    assert "vscodeclaude" in label
    assert "commands" not in label["vscodeclaude"]


REVIEW_LABELS = [
    ("plan_review_bot", "status-14:plan-review-bot", "bot_pickup"),
    ("plan_reviewing", "status-14i:plan-reviewing", "bot_busy"),
    ("code_review_bot", "status-17:code-review-bot", "bot_pickup"),
    ("code_reviewing", "status-17i:code-reviewing", "bot_busy"),
    ("plan_review_failed", "status-14f:plan-review-failed", "human_action"),
    (
        "plan_review_timeout",
        "status-14f-timeout:plan-review-llm-timeout",
        "human_action",
    ),
    ("plan_review_mcp", "status-14f-mcp:plan-review-mcp-unavailable", "human_action"),
    ("code_review_failed", "status-17f:code-review-failed", "human_action"),
    ("code_review_ci", "status-17f-ci:code-review-ci-fix-needed", "human_action"),
    (
        "code_review_timeout",
        "status-17f-timeout:code-review-llm-timeout",
        "human_action",
    ),
    ("code_review_mcp", "status-17f-mcp:code-review-mcp-unavailable", "human_action"),
    (
        "code_review_open_tasks",
        "status-17f-tasks:code-review-open-tasks",
        "human_action",
    ),
    (
        "code_review_ci_unknown",
        "status-17f-ci-unknown:code-review-ci-unknown",
        "human_action",
    ),
]

REVIEW_FAILURE_IDS = [
    "plan_review_failed",
    "plan_review_timeout",
    "plan_review_mcp",
    "code_review_failed",
    "code_review_ci",
    "code_review_timeout",
    "code_review_mcp",
    "code_review_ci_unknown",
]


@pytest.mark.parametrize("internal_id,name,category", REVIEW_LABELS)
def test_review_labels_present(internal_id: str, name: str, category: str) -> None:
    """Each of the 15 review labels exists with the expected name and category."""
    config = load_labels_config(get_labels_config_path())
    label = next(
        (
            entry
            for entry in config["workflow_labels"]
            if entry["internal_id"] == internal_id
        ),
        None,
    )
    assert label is not None, f"Missing review label: {internal_id}"
    assert label["name"] == name
    assert label["category"] == category


def test_review_labels_mapped_by_lookups() -> None:
    """build_label_lookups maps every new review label id to its name."""
    config = load_labels_config(get_labels_config_path())
    lookups = build_label_lookups(config)
    for internal_id, name, _category in REVIEW_LABELS:
        assert lookups["id_to_name"][internal_id] == name
        assert name in lookups["all_names"]
        assert lookups["name_to_id"][name] == internal_id


def test_review_bot_busy_labels_have_stale_timeout() -> None:
    """The two bot_busy review labels carry a positive stale_timeout_minutes."""
    config = load_labels_config(get_labels_config_path())
    for internal_id in ("plan_reviewing", "code_reviewing"):
        label = next(
            entry
            for entry in config["workflow_labels"]
            if entry["internal_id"] == internal_id
        )
        assert isinstance(label.get("stale_timeout_minutes"), int)
        assert label["stale_timeout_minutes"] > 0


@pytest.mark.parametrize("internal_id", REVIEW_FAILURE_IDS)
def test_review_failure_labels_shape(internal_id: str) -> None:
    """Review failure labels are failure:true and launch /check_branch_status."""
    config = load_labels_config(get_labels_config_path())
    label = next(
        entry
        for entry in config["workflow_labels"]
        if entry["internal_id"] == internal_id
    )
    assert label.get("failure") is True
    assert "vscodeclaude" in label
    assert label["vscodeclaude"].get("commands") == ["/check_branch_status"]


def test_open_tasks_label_recovery_command() -> None:
    """code_review_open_tasks is a failure label recovered via /implementation_finalise."""
    config = load_labels_config(get_labels_config_path())
    label = next(
        entry
        for entry in config["workflow_labels"]
        if entry["internal_id"] == "code_review_open_tasks"
    )
    assert label["failure"] is True
    assert label["vscodeclaude"]["commands"] == ["/implementation_finalise"]


ISSUE_ANALYSIS_LABELS = [
    ("issue_analysis_bot", "status-11:issue-analysis-bot", "bot_pickup"),
    (
        "issue_analysis_auto_bot",
        "status-11a:issue-analysis-auto-bot",
        "bot_pickup",
    ),
    ("issue_analysing", "status-11i:issue-analysing", "bot_busy"),
    ("issue_analysing_auto", "status-11ai:issue-analysing-auto", "bot_busy"),
    ("issue_your_turn", "status-11q:issue-your-turn", "human_action"),
    ("issue_analysis_failed", "status-11f:issue-analysis-failed", "human_action"),
    (
        "issue_analysis_timeout",
        "status-11f-timeout:issue-analysis-llm-timeout",
        "human_action",
    ),
    (
        "issue_analysis_mcp",
        "status-11f-mcp:issue-analysis-mcp-unavailable",
        "human_action",
    ),
]

ISSUE_ANALYSIS_FAILURE_IDS = [
    "issue_analysis_failed",
    "issue_analysis_timeout",
    "issue_analysis_mcp",
]


def _bundled_label(internal_id: str) -> dict[str, Any]:
    """Return the bundled label entry with the given internal_id."""
    config = load_labels_config(get_labels_config_path())
    label: dict[str, Any] = next(
        entry
        for entry in config["workflow_labels"]
        if entry["internal_id"] == internal_id
    )
    return label


@pytest.mark.parametrize("internal_id,name,category", ISSUE_ANALYSIS_LABELS)
def test_issue_analysis_labels_present(
    internal_id: str, name: str, category: str
) -> None:
    """Each issue-analysis label exists with its name and category."""
    config = load_labels_config(get_labels_config_path())
    label = next(
        (
            entry
            for entry in config["workflow_labels"]
            if entry["internal_id"] == internal_id
        ),
        None,
    )
    assert label is not None, f"Missing issue-analysis label: {internal_id}"
    assert label["name"] == name
    assert label["category"] == category


def test_issue_analysis_labels_mapped_by_lookups() -> None:
    """build_label_lookups maps every issue-analysis label id to its name."""
    config = load_labels_config(get_labels_config_path())
    lookups = build_label_lookups(config)
    for internal_id, name, _category in ISSUE_ANALYSIS_LABELS:
        assert lookups["id_to_name"][internal_id] == name
        assert name in lookups["all_names"]
        assert lookups["name_to_id"][name] == internal_id


def test_issue_analysing_has_stale_timeout() -> None:
    """status-11i is reset as stale after 30 minutes."""
    assert _bundled_label("issue_analysing")["stale_timeout_minutes"] == 30


def test_issue_analysing_auto_has_stale_timeout() -> None:
    """status-11ai is reset as stale after 30 minutes."""
    assert _bundled_label("issue_analysing_auto")["stale_timeout_minutes"] == 30


@pytest.mark.parametrize("internal_id", ISSUE_ANALYSIS_FAILURE_IDS)
def test_issue_analysis_failure_labels_shape(internal_id: str) -> None:
    """The 11f* labels are red failures that launch /check_branch_status."""
    label = _bundled_label(internal_id)
    assert label["failure"] is True
    assert label["attention"] == "red"
    assert label["vscodeclaude"]["commands"] == ["/check_branch_status"]
    assert "requires_branch" not in label["vscodeclaude"]


def test_issue_your_turn_label_shape() -> None:
    """status-11q opens no session and promotes like status-01 on approval."""
    label = _bundled_label("issue_your_turn")
    assert "vscodeclaude" in label
    assert "commands" not in label["vscodeclaude"]
    assert label["promotes_to"] == "status-02:awaiting-planning"
    assert label["promotes_to_when_blocked"] == "status-01b:analysed-awaiting-blocker"


def test_review_labels_config_validates() -> None:
    """Bundled config with review labels still passes validate_labels_config."""
    config = load_labels_config(get_labels_config_path())
    validate_labels_config(config)  # Should not raise


def test_only_pr_created_has_bots_follow_up() -> None:
    """mcp-coder watch keeps watching on these labels; only status-10 qualifies."""
    config = load_labels_config(get_labels_config_path())
    names = [
        label["name"]
        for label in config["workflow_labels"]
        if label.get("bots_follow_up")
    ]
    assert names == ["status-10:pr-created"]
