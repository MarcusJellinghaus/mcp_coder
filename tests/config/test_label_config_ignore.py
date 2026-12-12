"""Tests for the ignore-label accessors of config/label_config.py."""

import dataclasses
from collections.abc import Callable
from typing import Any

import pytest

from mcp_coder.config.label_config import (
    IgnoreLabel,
    get_epic_label_names,
    get_ignore_label_names,
    get_ignore_label_specs,
    get_labels_config_path,
    ignore_labels_by_name,
    load_labels_config,
    validate_labels_config,
)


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
