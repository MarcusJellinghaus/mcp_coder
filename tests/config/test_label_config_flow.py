"""Tests for the flow field in config/label_config.py."""

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    get_labels_config_path,
    load_labels_config,
    validate_labels_config,
)


def _label(
    label_id: str, flow: Any = None, failure: bool = False, default: bool = False
) -> dict[str, Any]:
    """Return one workflow label that passes validation on its own."""
    label: dict[str, Any] = {
        "internal_id": label_id,
        "name": label_id,
        "color": "000000",
        "description": label_id,
        "category": "human_action",
    }
    if default:
        label["default"] = True
    if failure:
        label["failure"] = True
    if flow is not None:
        label["flow"] = flow
    return label


def _config(*labels: dict[str, Any]) -> dict[str, Any]:
    return {"workflow_labels": [_label("base", default=True), *labels]}


class TestValidateFlow:
    """Tests for the flow checks of validate_labels_config()."""

    def test_bool_flow_raises(self) -> None:
        """A bool is not accepted as an int."""
        with pytest.raises(ValueError, match=r"Label 'a': flow True must be an int"):
            validate_labels_config(_config(_label("a", flow=True)))

    def test_str_flow_raises(self) -> None:
        """A string value is rejected."""
        with pytest.raises(ValueError, match=r"Label 'a': flow '10'"):
            validate_labels_config(_config(_label("a", flow="10")))

    def test_shared_value_without_failure_raises(self) -> None:
        """Two non-failure labels may not share a value."""
        with pytest.raises(ValueError, match=r"'a'.*'b'.*share flow 10"):
            validate_labels_config(_config(_label("a", flow=10), _label("b", flow=10)))

    def test_shared_value_failure_and_non_failure_raises(self) -> None:
        """A failure label may not share a value with a non-failure label."""
        with pytest.raises(ValueError, match=r"share flow 10"):
            validate_labels_config(
                _config(_label("a", flow=10, failure=True), _label("b", flow=10))
            )

    def test_shared_value_between_failure_labels_passes(self) -> None:
        """Failure labels of one family share a value."""
        validate_labels_config(
            _config(
                _label("a", flow=10, failure=True), _label("b", flow=10, failure=True)
            )
        )

    def test_distinct_values_and_missing_flow_pass(self) -> None:
        """Distinct values are valid; the field is optional."""
        validate_labels_config(
            _config(_label("a", flow=10), _label("b", flow=20), _label("c"))
        )


class TestBundledFlow:
    """The bundled labels.json sets flow on every workflow label."""

    def test_every_workflow_label_has_flow(self) -> None:
        """Each workflow label sets flow."""
        config = load_labels_config(get_labels_config_path())
        missing = [
            label["internal_id"]
            for label in config["workflow_labels"]
            if "flow" not in label
        ]
        assert not missing

    def test_bundled_config_validates(self) -> None:
        """The bundled flow values pass validation."""
        validate_labels_config(load_labels_config(get_labels_config_path()))
