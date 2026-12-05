"""Tests for config/label_config.py shared configuration loading module."""

# ruff: noqa: S324

import dataclasses
import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.config.label_config import (
    IgnoreLabel,
    build_label_lookups,
    get_epic_label_names,
    get_ignore_label_names,
    get_ignore_label_specs,
    get_labels_config_path,
    get_promotions,
    ignore_labels_by_name,
    load_labels_config,
    validate_labels_config,
)


def test_load_bundled_labels_config() -> None:
    """Regression test: bundled labels.json is loadable via importlib.resources."""
    bundled_ref = get_labels_config_path()
    config = load_labels_config(bundled_ref)

    assert isinstance(config["workflow_labels"], list)
    assert len(config["workflow_labels"]) > 0

    required_keys = {"internal_id", "name", "color", "description", "category"}
    for label in config["workflow_labels"]:
        assert required_keys.issubset(label.keys()), (
            f"Label missing required keys: {required_keys - label.keys()}"
        )

    assert isinstance(config["ignore_labels"], list)


def test_load_labels_config_valid() -> None:
    """Test loading valid labels.json"""
    # Use the test fixture
    test_config_path = Path("tests/workflows/config/test_labels.json")

    # Should load successfully
    config = load_labels_config(test_config_path)

    # Verify structure
    assert isinstance(config, dict)
    assert "workflow_labels" in config
    assert isinstance(config["workflow_labels"], list)
    assert len(config["workflow_labels"]) == 5  # Test fixture has 5 labels

    # Verify first label has required fields
    first_label = config["workflow_labels"][0]
    assert "internal_id" in first_label
    assert "name" in first_label
    assert "color" in first_label
    assert "description" in first_label
    assert "category" in first_label

    # Verify ignore_labels exists
    assert "ignore_labels" in config
    assert isinstance(config["ignore_labels"], list)


def test_load_labels_config_missing_file() -> None:
    """Test error handling for missing config file"""
    non_existent_path = Path("tests/workflows/config/non_existent.json")

    with pytest.raises(FileNotFoundError) as exc_info:
        load_labels_config(non_existent_path)

    assert "Label configuration not found" in str(exc_info.value)
    assert str(non_existent_path) in str(exc_info.value)


def test_load_labels_config_invalid_json(tmp_path: Path) -> None:
    """Test error handling for invalid JSON"""
    # Create a temporary file with invalid JSON
    invalid_json_file = tmp_path / "invalid.json"
    invalid_json_file.write_text("{ this is not valid JSON }", encoding="utf-8")

    with pytest.raises(json.JSONDecodeError):
        load_labels_config(invalid_json_file)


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


def test_review_labels_config_validates() -> None:
    """Bundled config with review labels still passes validate_labels_config."""
    config = load_labels_config(get_labels_config_path())
    validate_labels_config(config)  # Should not raise


def test_load_labels_config_missing_workflow_labels_key(tmp_path: Path) -> None:
    """Test error handling for missing workflow_labels key"""
    # Create a temporary file with valid JSON but missing required key
    missing_key_file = tmp_path / "missing_key.json"
    missing_key_file.write_text('{"other_key": []}', encoding="utf-8")

    with pytest.raises(ValueError) as exc_info:
        load_labels_config(missing_key_file)

    assert "Configuration missing required key: 'workflow_labels'" in str(
        exc_info.value
    )


class TestValidateLabelsConfig:
    """Tests for validate_labels_config()."""

    def test_valid_config_passes(self) -> None:
        """Bundled config should pass validation."""
        config = load_labels_config(get_labels_config_path())
        validate_labels_config(config)  # Should not raise

    def test_missing_default_raises(self) -> None:
        """Config with no default: true label raises ValueError."""
        config = {
            "workflow_labels": [
                {
                    "internal_id": "a",
                    "name": "a",
                    "color": "000000",
                    "description": "a",
                    "category": "human_action",
                },
            ]
        }
        with pytest.raises(ValueError, match="exactly one.*default"):
            validate_labels_config(config)

    def test_multiple_defaults_raises(self) -> None:
        """Config with two default: true labels raises ValueError."""
        config = {
            "workflow_labels": [
                {
                    "internal_id": "a",
                    "name": "a",
                    "color": "000000",
                    "description": "a",
                    "category": "human_action",
                    "default": True,
                },
                {
                    "internal_id": "b",
                    "name": "b",
                    "color": "111111",
                    "description": "b",
                    "category": "human_action",
                    "default": True,
                },
            ]
        }
        with pytest.raises(ValueError, match="exactly one.*default"):
            validate_labels_config(config)

    @pytest.mark.parametrize(
        ("fields", "message"),
        [
            ({"b": {"promotes_to": "x"}}, "not a workflow label"),
            (
                {"b": {"promotes_to": "c", "promotes_to_when_blocked": "x"}},
                "not a workflow label",
            ),
            ({"b": {"promotes_to": "f"}}, "failure"),
            (
                {"b": {"promotes_to": "c", "promotes_to_when_blocked": "f"}},
                "failure",
            ),
            ({"b": {"promotes_to_when_blocked": "c"}}, "requires promotes_to"),
            (
                {
                    "a": {"promotes_to": "c"},
                    "b": {"promotes_to": "c", "promotes_to_when_blocked": "b"},
                },
                "differ",
            ),
        ],
    )
    def test_invalid_promotions_raise(
        self, fields: dict[str, dict[str, str]], message: str
    ) -> None:
        """Bad promotes_to / promotes_to_when_blocked values raise ValueError."""
        with pytest.raises(ValueError, match=message):
            validate_labels_config(_promotion_config(fields))

    def test_promotion_to_own_label_passes(self) -> None:
        """promotes_to_when_blocked may name the label it is set on."""
        config = _promotion_config(
            {
                "a": {"promotes_to": "c", "promotes_to_when_blocked": "b"},
                "b": {"promotes_to": "c", "promotes_to_when_blocked": "b"},
            }
        )
        validate_labels_config(config)  # Should not raise

    def test_valid_promotion_passes(self) -> None:
        """promotes_to and promotes_to_when_blocked naming valid labels pass."""
        config = _promotion_config(
            {"a": {"promotes_to": "b", "promotes_to_when_blocked": "c"}}
        )
        validate_labels_config(config)  # Should not raise

    def test_config_without_new_fields_fails(self) -> None:
        """Config missing default field fails validation (exactly one required)."""
        config = {
            "workflow_labels": [
                {
                    "internal_id": "a",
                    "name": "a",
                    "color": "000000",
                    "description": "a",
                    "category": "human_action",
                },
                {
                    "internal_id": "b",
                    "name": "b",
                    "color": "111111",
                    "description": "b",
                    "category": "bot_pickup",
                },
            ]
        }
        with pytest.raises(ValueError, match="exactly one.*default"):
            validate_labels_config(config)

    @pytest.mark.parametrize(("field", "length"), [("name", 51), ("description", 101)])
    def test_field_too_long_raises(self, field: str, length: int) -> None:
        """Name or description over the GitHub limit raises ValueError."""
        label = {
            "internal_id": "long_label",
            "name": "a",
            "color": "000000",
            "description": "a",
            "category": "human_action",
            "default": True,
        }
        label[field] = "x" * length
        config = {"workflow_labels": [label]}
        with pytest.raises(ValueError, match=rf"long_label.*{field}.*{length}"):
            validate_labels_config(config)

    @pytest.mark.parametrize(("field", "length"), [("name", 50), ("description", 100)])
    def test_field_at_limit_passes(self, field: str, length: int) -> None:
        """Name or description exactly at the GitHub limit passes."""
        label = {
            "internal_id": "long_label",
            "name": "a",
            "color": "000000",
            "description": "a",
            "category": "human_action",
            "default": True,
        }
        label[field] = "x" * length
        config = {"workflow_labels": [label]}
        validate_labels_config(config)  # Should not raise

    @pytest.mark.parametrize(
        ("ignore_labels", "message"),
        [
            (
                [{"name": "wait", "color": "fbca04"}],
                r"Ignore label 'wait' is missing: description",
            ),
            (
                [{"color": "fbca04", "description": "d"}],
                r"Ignore label at index 0 is missing: name",
            ),
            (
                [{"name": "x" * 51, "color": "fbca04", "description": "d"}],
                r"name is 51 characters \(GitHub limit: 50\)",
            ),
            (
                [{"name": "wait", "color": "fbca04", "description": "x" * 101}],
                r"'wait' description is 101 characters \(GitHub limit: 100\)",
            ),
            (
                [
                    {"name": "blocked", "color": "d93f0b", "description": "d"},
                    {"name": "Blocked", "color": "d93f0b", "description": "d"},
                ],
                r"Duplicate ignore label name 'Blocked' \(case-insensitive\)",
            ),
            (
                [
                    {
                        "name": "wait",
                        "color": "fbca04",
                        "description": "d",
                        "epic": "yes",
                    }
                ],
                r"Ignore label 'wait' epic must be true or false",
            ),
        ],
    )
    def test_invalid_ignore_labels_raise(
        self, ignore_labels: list[dict[str, Any]], message: str
    ) -> None:
        """Bad ignore_labels entries raise ValueError naming the problem."""
        config = {
            "workflow_labels": [_minimal_workflow_label()],
            "ignore_labels": ignore_labels,
        }
        with pytest.raises(ValueError, match=message):
            validate_labels_config(config)

    @pytest.mark.parametrize("ignore_labels", [None, []])
    def test_absent_or_empty_ignore_labels_pass(
        self, ignore_labels: list[dict[str, str]] | None
    ) -> None:
        """Config without ignore_labels, or with an empty list, is valid."""
        config: dict[str, Any] = {"workflow_labels": [_minimal_workflow_label()]}
        if ignore_labels is not None:
            config["ignore_labels"] = ignore_labels
        validate_labels_config(config)  # Should not raise

    def test_ignore_label_at_limits_passes(self) -> None:
        """Ignore-label name of 50 and description of 100 characters pass."""
        config = {
            "workflow_labels": [_minimal_workflow_label()],
            "ignore_labels": [
                {"name": "x" * 50, "color": "fbca04", "description": "y" * 100}
            ],
        }
        validate_labels_config(config)  # Should not raise

    def test_ignore_label_epic_false_passes(self) -> None:
        """An ignore label with "epic": false is valid."""
        config = {
            "workflow_labels": [_minimal_workflow_label()],
            "ignore_labels": [
                {"name": "wait", "color": "fbca04", "description": "d", "epic": False}
            ],
        }
        validate_labels_config(config)  # Should not raise


def _minimal_workflow_label() -> dict[str, Any]:
    """Return one workflow label that passes validation on its own."""
    return {
        "internal_id": "a",
        "name": "a",
        "color": "000000",
        "description": "a",
        "category": "human_action",
        "default": True,
    }


def _promotion_config(fields: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Return a valid config of labels a (default), b, c, f (failure).

    Args:
        fields: Extra fields per label name, merged into that label.
    """
    labels: list[dict[str, Any]] = []
    for name in ("a", "b", "c", "f"):
        label: dict[str, Any] = {
            "internal_id": name,
            "name": name,
            "color": "000000",
            "description": name,
            "category": "human_action",
        }
        if name == "a":
            label["default"] = True
        if name == "f":
            label["failure"] = True
        label.update(fields.get(name, {}))
        labels.append(label)
    return {"workflow_labels": labels}


class TestGetPromotions:
    """Tests for get_promotions()."""

    def test_returns_tuples_in_list_order(self) -> None:
        """Each label with promotes_to yields (current, to, when_blocked)."""
        config = _promotion_config(
            {
                "a": {"promotes_to": "c", "promotes_to_when_blocked": "b"},
                "b": {"promotes_to": "a"},
            }
        )
        assert get_promotions(config) == [("a", "c", "b"), ("b", "a", None)]

    def test_label_without_promotes_to_is_skipped(self) -> None:
        """Labels without promotes_to produce no entry."""
        config = _promotion_config({"c": {"promotes_to": "b"}})
        assert get_promotions(config) == [("c", "b", None)]

    def test_bundled_config(self) -> None:
        """The bundled labels.json promotes 01, 01b, 04 and 07."""
        config = load_labels_config(get_labels_config_path())
        assert get_promotions(config) == [
            (
                "status-01:created",
                "status-02:awaiting-planning",
                "status-01b:analysed-awaiting-blocker",
            ),
            (
                "status-01b:analysed-awaiting-blocker",
                "status-02:awaiting-planning",
                "status-01b:analysed-awaiting-blocker",
            ),
            ("status-04:plan-review", "status-05:plan-ready", None),
            ("status-07:code-review", "status-08:ready-pr", None),
        ]


class TestGetIgnoreLabelNames:
    """Tests for get_ignore_label_names()."""

    def test_returns_names_in_configured_case(self) -> None:
        """Names are returned as configured, in order."""
        config = {
            "ignore_labels": [
                {"name": "Overview", "color": "d4c5f9", "description": "d"},
                {"name": "blocked", "color": "d93f0b", "description": "d"},
            ]
        }
        assert get_ignore_label_names(config) == ["Overview", "blocked"]

    def test_missing_key_returns_empty_list(self) -> None:
        """A config without ignore_labels yields no names."""
        assert not get_ignore_label_names({"workflow_labels": []})


class TestBundledIgnoreLabels:
    """The bundled labels.json defines the ignore labels as full objects."""

    def test_names(self) -> None:
        """Bundled ignore-label names are Overview, Epic, blocked and wait."""
        config = load_labels_config(get_labels_config_path())
        assert get_ignore_label_names(config) == [
            "Overview",
            "Epic",
            "blocked",
            "wait",
        ]

    def test_epic_label_names(self) -> None:
        """Overview and Epic are the bundled epic labels."""
        config = load_labels_config(get_labels_config_path())
        assert get_epic_label_names(config) == ["Overview", "Epic"]

    def test_each_has_name_color_description(self) -> None:
        """Each ignore label has name, color and a 6-hex-char color without '#'."""
        config = load_labels_config(get_labels_config_path())
        for label in config["ignore_labels"]:
            assert {"name", "color", "description"}.issubset(label.keys())
            assert len(label["color"]) == 6, label["name"]
            int(label["color"], 16)  # raises ValueError if not hex

    def test_bundled_config_validates(self) -> None:
        """Bundled config with object-form ignore labels passes validation."""
        validate_labels_config(load_labels_config(get_labels_config_path()))


_SPEC_CONFIG: dict[str, Any] = {
    "ignore_labels": [
        {"name": "Overview", "color": "d4c5f9", "description": "d", "epic": True},
        {"name": "blocked", "color": "d93f0b", "description": "d"},
    ]
}


class TestIgnoreLabelSpecs:
    """Tests for IgnoreLabel and the accessors built on it."""

    def test_specs_in_file_order(self) -> None:
        """Each entry becomes an IgnoreLabel; a missing epic key means False."""
        specs = get_ignore_label_specs(_SPEC_CONFIG)
        assert specs == [
            IgnoreLabel("Overview", "d4c5f9", "d", True),
            IgnoreLabel("blocked", "d93f0b", "d"),
        ]
        assert specs[1].epic is False

    def test_spec_is_frozen_and_hashable(self) -> None:
        """IgnoreLabel cannot be mutated and can be hashed."""
        spec = get_ignore_label_specs(_SPEC_CONFIG)[0]
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(spec, "name", "x")  # noqa: B010  # mypy rejects spec.name = ...
        hash(spec)

    def test_by_name_keys_are_lowercase(self) -> None:
        """ignore_labels_by_name() keys on the lower-cased name."""
        by_name = ignore_labels_by_name(_SPEC_CONFIG)
        specs = get_ignore_label_specs(_SPEC_CONFIG)
        assert set(by_name) == {"overview", "blocked"}
        assert by_name["overview"] == specs[0]
        assert by_name["blocked"] == specs[1]

    @pytest.mark.parametrize(
        "accessor",
        [get_ignore_label_specs, ignore_labels_by_name, get_epic_label_names],
    )
    def test_missing_key_returns_empty(
        self, accessor: Callable[[dict[str, Any]], Any]
    ) -> None:
        """A config without ignore_labels yields an empty result."""
        assert not accessor({"workflow_labels": []})


def test_get_labels_config_path_takes_no_parameters() -> None:
    """The bundled labels are the only source; no per-repo lookup exists."""
    assert not inspect.signature(get_labels_config_path).parameters


def test_only_pr_created_has_bots_follow_up() -> None:
    """jenkins_watch keeps watching on these labels; only status-10 qualifies."""
    config = load_labels_config(get_labels_config_path())
    names = [
        label["name"]
        for label in config["workflow_labels"]
        if label.get("bots_follow_up")
    ]
    assert names == ["status-10:pr-created"]
