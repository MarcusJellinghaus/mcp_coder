"""Tests for the attention field in config/label_config.py."""

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    get_label_attention,
    get_labels_config_path,
    load_labels_config,
    validate_labels_config,
)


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


class TestValidateAttention:
    """Tests for the attention checks of validate_labels_config()."""

    def test_invalid_attention_raises(self) -> None:
        """An attention value outside the three levels names label and value."""
        label = _minimal_workflow_label()
        label["attention"] = "orange"
        with pytest.raises(ValueError, match=r"Label 'a': attention 'orange'"):
            validate_labels_config({"workflow_labels": [label]})

    @pytest.mark.parametrize("level", ["yellow", "red", "dark_red"])
    def test_valid_attention_passes(self, level: str) -> None:
        """Each of the three attention levels is valid."""
        label = _minimal_workflow_label()
        label["attention"] = level
        validate_labels_config({"workflow_labels": [label]})  # Should not raise

    def test_label_without_attention_passes(self) -> None:
        """The attention field is optional."""
        validate_labels_config({"workflow_labels": [_minimal_workflow_label()]})


class TestBundledAttention:
    """The bundled labels.json sets the hub attention level per label."""

    @staticmethod
    def _attention() -> dict[str, str]:
        return get_label_attention(load_labels_config(get_labels_config_path()))

    def test_every_failure_label_has_attention(self) -> None:
        """Each "failure": true label sets an attention level."""
        config = load_labels_config(get_labels_config_path())
        missing = [
            label["internal_id"]
            for label in config["workflow_labels"]
            if label.get("failure") and "attention" not in label
        ]
        assert not missing

    @pytest.mark.parametrize(
        ("internal_id", "level"),
        [
            ("merge_conflict", "yellow"),
            ("fixing_merge_conflict", "yellow"),
            ("failing_ci", "yellow"),
            ("fixing_ci", "yellow"),
            ("pr_review_comments", "red"),
            ("pr_ci_failed", "red"),
            ("merge_failed", "dark_red"),
        ],
    )
    def test_level(self, internal_id: str, level: str) -> None:
        """Automation-handled labels are yellow, human ones red or dark red."""
        assert self._attention()[internal_id] == level

    @pytest.mark.parametrize("internal_id", ["pr_created", "created"])
    def test_no_attention(self, internal_id: str) -> None:
        """Labels without the field are absent from the accessor's result."""
        assert internal_id not in self._attention()

    def test_bundled_config_validates(self) -> None:
        """The bundled attention values pass validation."""
        validate_labels_config(load_labels_config(get_labels_config_path()))


def test_get_label_attention_returns_only_labels_that_set_it() -> None:
    """get_label_attention() maps internal_id to level, skipping unset labels."""
    config = {
        "workflow_labels": [
            {"internal_id": "a", "attention": "red"},
            {"internal_id": "b"},
            {"internal_id": "c", "attention": "yellow"},
        ]
    }
    assert get_label_attention(config) == {"a": "red", "c": "yellow"}


def test_get_label_attention_skips_entry_without_internal_id() -> None:
    """An entry with attention but no internal_id is skipped, not a KeyError."""
    config = {"workflow_labels": [{"name": "x", "attention": "red"}]}
    assert not get_label_attention(config)
