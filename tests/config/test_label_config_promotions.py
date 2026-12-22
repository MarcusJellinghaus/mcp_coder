"""Tests for promotes_to / promotes_to_when_blocked in config/label_config.py."""

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    catalogue_from_config,
    load_label_catalogue,
    validate_labels_config,
)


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


class TestValidatePromotions:
    """Tests for the promotion checks of validate_labels_config()."""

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


class TestPromotions:
    """Tests for LabelCatalogue.promotions()."""

    def test_returns_tuples_in_list_order(self) -> None:
        """Each label with promotes_to yields (current, to, when_blocked)."""
        config = _promotion_config(
            {
                "a": {"promotes_to": "c", "promotes_to_when_blocked": "b"},
                "b": {"promotes_to": "a"},
            }
        )
        assert catalogue_from_config(config).promotions() == (
            ("a", "c", "b"),
            ("b", "a", None),
        )

    def test_label_without_promotes_to_is_skipped(self) -> None:
        """Labels without promotes_to produce no entry."""
        config = _promotion_config({"c": {"promotes_to": "b"}})
        assert catalogue_from_config(config).promotions() == (("c", "b", None),)

    def test_bundled_config(self) -> None:
        """The bundled labels.json promotes 01, 01b, 04, 07 and 11q."""
        assert list(load_label_catalogue().promotions()) == [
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
            (
                "status-11q:issue-your-turn",
                "status-02:awaiting-planning",
                "status-01b:analysed-awaiting-blocker",
            ),
        ]
