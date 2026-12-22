"""Tests for the ignore-label accessors of config/label_config.py."""

import dataclasses
from collections.abc import Callable
from typing import Any

import pytest

from mcp_coder.config.label_config import (
    IgnoreLabel,
    catalogue_from_config,
    get_ignore_label_specs,
    get_ignore_status_label_names,
    get_labels_config_path,
    load_label_catalogue,
    load_labels_config,
    validate_labels_config,
)
from tests.label_data import minimal_labels_config


class TestCatalogueIgnoreLabelNames:
    """Ignore-label names of the catalogue."""

    def test_returns_names_in_configured_case(self) -> None:
        """Names are kept as configured, in order."""
        config = {
            **minimal_labels_config(),
            "ignore_labels": [
                {"name": "Overview", "color": "d4c5f9", "description": "d"},
                {"name": "blocked", "color": "d93f0b", "description": "d"},
            ],
        }
        catalogue = catalogue_from_config(config)
        assert [s.name for s in catalogue.ignore_labels] == ["Overview", "blocked"]

    def test_missing_key_returns_empty(self) -> None:
        """A config without ignore_labels yields no names."""
        config = minimal_labels_config()
        del config["ignore_labels"]
        assert not catalogue_from_config(config).ignore_labels


class TestBundledIgnoreLabels:
    """The bundled labels.json defines the ignore labels as full objects."""

    def test_names(self) -> None:
        """Bundled ignore-label names are Epic, blocked and wait."""
        catalogue = load_label_catalogue()
        assert [s.name for s in catalogue.ignore_labels] == ["Epic", "blocked", "wait"]

    def test_epic_label_names(self) -> None:
        """Epic is the only bundled epic label."""
        catalogue = load_label_catalogue()
        assert catalogue.has_epic_label(["Epic"]) is True
        assert catalogue.has_epic_label(["blocked", "wait"]) is False

    def test_ignore_status_label_names(self) -> None:
        """Epic replaces the status; blocked and wait do not."""
        config = load_labels_config(get_labels_config_path())
        assert get_ignore_status_label_names(config) == ["Epic"]
        catalogue = load_label_catalogue()
        blocked = catalogue.ignore_label("blocked")
        wait = catalogue.ignore_label("wait")
        assert blocked is not None and wait is not None
        assert blocked.ignore_status is False
        assert wait.ignore_status is False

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
        assert specs[0].ignore_status is False

    def test_ignore_status_flag_read(self) -> None:
        """The ignore_status key becomes IgnoreLabel.ignore_status."""
        config = {
            "ignore_labels": [
                {
                    "name": "Epic",
                    "color": "d4c5f9",
                    "description": "d",
                    "ignore_status": True,
                },
                {"name": "wait", "color": "fbca04", "description": "d"},
            ]
        }
        specs = get_ignore_label_specs(config)
        assert specs[0].ignore_status is True
        assert specs[1].ignore_status is False
        assert get_ignore_status_label_names(config) == ["Epic"]

    def test_spec_is_frozen_and_hashable(self) -> None:
        """IgnoreLabel cannot be mutated and can be hashed."""
        spec = get_ignore_label_specs(_SPEC_CONFIG)[0]
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(spec, "name", "x")  # noqa: B010  # mypy rejects spec.name = ...
        hash(spec)

    def test_lookup_ignores_case(self) -> None:
        """catalogue.ignore_label() matches the lower-cased name."""
        catalogue = catalogue_from_config({**minimal_labels_config(), **_SPEC_CONFIG})
        specs = get_ignore_label_specs(_SPEC_CONFIG)
        assert catalogue.ignore_label("OVERVIEW") == specs[0]
        assert catalogue.ignore_label("Blocked") == specs[1]
        assert catalogue.has_epic_label(["overview"]) is True
        assert catalogue.has_epic_label(["blocked"]) is False

    @pytest.mark.parametrize(
        "accessor",
        [get_ignore_label_specs, get_ignore_status_label_names],
    )
    def test_missing_key_returns_empty(
        self, accessor: Callable[[dict[str, Any]], Any]
    ) -> None:
        """A config without ignore_labels yields an empty result."""
        assert not accessor({"workflow_labels": []})


def _workflow_label(**extra: Any) -> dict[str, Any]:
    """Return one workflow label that passes validation on its own."""
    return {
        "internal_id": "a",
        "name": "a",
        "color": "000000",
        "description": "a",
        "category": "human_action",
        "default": True,
        **extra,
    }


class TestIgnoreStatusValidation:
    """validate_labels_config() accepts ignore_status only as a bool on ignore labels."""

    def test_bool_on_ignore_label_passes(self) -> None:
        """True and False are both valid on an ignore label."""
        config = {
            "workflow_labels": [_workflow_label()],
            "ignore_labels": [
                {
                    "name": "E",
                    "color": "d4c5f9",
                    "description": "d",
                    "ignore_status": True,
                },
                {
                    "name": "w",
                    "color": "fbca04",
                    "description": "d",
                    "ignore_status": False,
                },
            ],
        }
        validate_labels_config(config)  # Should not raise

    def test_non_bool_on_ignore_label_raises(self) -> None:
        """A non-bool ignore_status on an ignore label is rejected."""
        config = {
            "workflow_labels": [_workflow_label()],
            "ignore_labels": [
                {
                    "name": "E",
                    "color": "d4c5f9",
                    "description": "d",
                    "ignore_status": "yes",
                }
            ],
        }
        with pytest.raises(
            ValueError, match=r"Ignore label 'E' ignore_status must be true or false"
        ):
            validate_labels_config(config)

    def test_on_workflow_label_raises(self) -> None:
        """ignore_status on a workflow label is rejected."""
        config = {"workflow_labels": [_workflow_label(ignore_status=True)]}
        with pytest.raises(
            ValueError,
            match=r"Label 'a': ignore_status is only valid on ignore labels",
        ):
            validate_labels_config(config)

    def test_on_hub_label_raises(self) -> None:
        """ignore_status on a hub label is rejected."""
        config = {
            "workflow_labels": [_workflow_label()],
            "hub_labels": [
                {
                    "name": "f",
                    "color": "fbca04",
                    "description": "d",
                    "ignore_status": False,
                }
            ],
        }
        with pytest.raises(
            ValueError,
            match=r"Hub label 'f': ignore_status is only valid on ignore labels",
        ):
            validate_labels_config(config)
