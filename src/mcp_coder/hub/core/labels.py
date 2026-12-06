"""Label catalogue: the bundled ``labels.json`` workflow labels by name.

Leaf module: imports nothing from ``hub.core``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, cast

from mcp_coder.config.label_config import (
    get_ignore_label_names,
    get_labels_config_path,
    load_labels_config,
)

Category = Literal["human_action", "bot_pickup", "bot_busy"]
_CATEGORIES: frozenset[str] = frozenset({"human_action", "bot_pickup", "bot_busy"})


@dataclass(frozen=True)
class StatusInfo:
    """One workflow (``status-*``) label of the catalogue."""

    name: str
    internal_id: str
    short: str
    color: str
    description: str
    category: Category | None
    default: bool


@dataclass(frozen=True)
class LabelCatalogue:
    """Workflow labels by name, the default status and the ignore labels."""

    statuses: Mapping[str, StatusInfo]
    default_status: str | None
    ignore_labels: tuple[str, ...] = ()

    def status(self, name: str) -> StatusInfo | None:
        """Return the workflow label with this name; ``None`` if unknown."""
        return self.statuses.get(name)


def short_name(name: str) -> str:
    """Return the status prefix, e.g. ``"01"`` for ``status-01:created``."""
    return name.split(":")[0].removeprefix("status-")


def _status_info(entry: Mapping[str, Any]) -> StatusInfo:
    name = str(entry["name"])
    category = entry.get("category")
    return StatusInfo(
        name=name,
        internal_id=str(entry.get("internal_id", "")),
        short=short_name(name),
        color=str(entry.get("color", "")),
        description=str(entry.get("description", "")),
        category=cast(Category, category) if category in _CATEGORIES else None,
        default=bool(entry.get("default", False)),
    )


def catalogue_from_config(config: Mapping[str, Any]) -> LabelCatalogue:
    """Build the catalogue from a parsed ``labels.json`` dict.

    Returns:
        The ``workflow_labels`` entries by name, the ``default: true`` label's
        name and the ignore-label names.
    """
    statuses = {
        info.name: info
        for info in (_status_info(entry) for entry in config.get("workflow_labels", []))
    }
    default_status = next(
        (info.name for info in statuses.values() if info.default), None
    )
    return LabelCatalogue(
        statuses=statuses,
        default_status=default_status,
        ignore_labels=tuple(get_ignore_label_names(dict(config))),
    )


def load_label_catalogue() -> LabelCatalogue:
    """Load the catalogue from the bundled ``labels.json``.

    Returns:
        The catalogue built by ``catalogue_from_config``.
    """
    return catalogue_from_config(load_labels_config(get_labels_config_path()))
