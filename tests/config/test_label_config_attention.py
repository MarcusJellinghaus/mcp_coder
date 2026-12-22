"""Tests for the attention field in config/label_config.py."""

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    load_label_catalogue,
    validate_labels_config,
)
from tests.config.bundled_labels import bundled_labels_config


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
        return {
            info.internal_id: info.attention
            for info in load_label_catalogue().statuses.values()
            if info.attention is not None
        }

    def test_every_failure_label_has_attention(self) -> None:
        """Each "failure": true label sets an attention level."""
        missing = [
            info.internal_id
            for info in load_label_catalogue().statuses.values()
            if info.failure and info.attention is None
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
        validate_labels_config(bundled_labels_config())
