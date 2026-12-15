"""Label catalogue: the bundled ``labels.json`` workflow labels by name.

Leaf module: imports nothing from ``hub.core``.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal, cast

from mcp_coder.config.label_config import (
    ATTENTION_LEVELS,
    IgnoreLabel,
    get_favourite_label_names,
    get_ignore_label_names,
    get_labels_config_path,
    ignore_labels_by_name,
    load_labels_config,
)
from mcp_coder.config.workflow_mapping import STEP_OF_LABEL
from mcp_coder.jenkins_operations.console_log import status_labels

logger = logging.getLogger(__name__)

Category = Literal["human_action", "bot_pickup", "bot_busy"]
_CATEGORIES: frozenset[str] = frozenset({"human_action", "bot_pickup", "bot_busy"})

AttentionLevel = Literal["yellow", "red", "dark_red"]
# Unknown attention values already logged; local de-dup because this leaf
# module cannot import the hub's warn_once.
_logged_attention: set[str] = set()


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
    attention: AttentionLevel | None = None
    # labels.json "failure": true
    failure: bool = False
    # Non-empty vscodeclaude.commands: a VSCodeClaude session can start here
    session_eligible: bool = False
    # First vscodeclaude.commands entry; for bot statuses, the STEP_OF_LABEL workflow
    step: str | None = None
    # labels.json "flow": workflow position; None when the label has none
    flow: int | None = None
    # labels.json "bots_follow_up": bots keep acting on a human-action label
    bots_follow_up: bool = False
    # labels.json vscodeclaude.commands, in file order
    commands: tuple[str, ...] = ()


@dataclass(frozen=True)
class LabelCatalogue:
    """Workflow labels by name, the default status, ignore and favourite labels."""

    statuses: Mapping[str, StatusInfo]
    default_status: str | None
    ignore_labels: tuple[str, ...] = ()
    # Keys lower-cased; look up with ``label.lower()``
    ignore_specs: Mapping[str, IgnoreLabel] = field(default_factory=dict)
    # Casefolded names of the hub labels with ``"pinned": true``.
    favourite_labels: frozenset[str] = frozenset()

    def status(self, name: str) -> StatusInfo | None:
        """Return the workflow label with this name; ``None`` if unknown."""
        return self.statuses.get(name)

    def ignore_status_label(self, labels: Iterable[str]) -> IgnoreLabel | None:
        """Return the issue's first ``ignore_status`` label in ``labels.json`` order.

        ``name`` is the label as written on the issue; ``None`` without one.
        """
        on_issue = {label.lower(): label for label in labels}
        for key, spec in self.ignore_specs.items():
            if spec.ignore_status and key in on_issue:
                return replace(spec, name=on_issue[key])
        return None


def short_name(name: str) -> str:
    """Return the status prefix, e.g. ``"01"`` for ``status-01:created``."""
    return name.split(":")[0].removeprefix("status-")


def non_status_labels(names: Sequence[str]) -> tuple[str, ...]:
    """Return the labels that are not workflow (``status-*``) labels, in order.

    One definition for the Labels column, the label groups, the extra-labels
    selector and the Also show labels… checklist.
    """
    status = set(status_labels(list(names)))
    return tuple(name for name in names if name not in status)


def _attention(value: object) -> AttentionLevel | None:
    """Return the level; any other value, a non-string too, is logged once as None."""
    if value is None:
        return None
    if isinstance(value, str) and value in ATTENTION_LEVELS:
        return cast(AttentionLevel, value)
    shown = repr(value)
    if shown not in _logged_attention:
        _logged_attention.add(shown)
        logger.warning("labels.json: unknown attention %s, ignored", shown)
    return None


def _status_info(entry: Mapping[str, Any]) -> StatusInfo:
    name = str(entry["name"])
    category = entry.get("category")
    commands = (entry.get("vscodeclaude") or {}).get("commands") or []
    step = str(commands[0]) if commands else STEP_OF_LABEL.get(name)
    return StatusInfo(
        name=name,
        internal_id=str(entry.get("internal_id", "")),
        short=short_name(name),
        color=str(entry.get("color", "")),
        description=str(entry.get("description", "")),
        category=cast(Category, category) if category in _CATEGORIES else None,
        default=bool(entry.get("default", False)),
        attention=_attention(entry.get("attention")),
        failure=bool(entry.get("failure", False)),
        session_eligible=bool(commands),
        step=step,
        flow=entry.get("flow"),
        bots_follow_up=bool(entry.get("bots_follow_up", False)),
        commands=tuple(str(command) for command in commands),
    )


def catalogue_from_config(config: Mapping[str, Any]) -> LabelCatalogue:
    """Build the catalogue from a parsed ``labels.json`` dict.

    Returns:
        The ``workflow_labels`` entries by name, the ``default: true`` label's
        name, the ignore-label names, the ignore-label specs and the casefolded
        favourite-label names.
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
        ignore_specs=ignore_labels_by_name(dict(config)),
        favourite_labels=frozenset(
            name.casefold() for name in get_favourite_label_names(dict(config))
        ),
    )


def load_label_catalogue() -> LabelCatalogue:
    """Load the catalogue from the bundled ``labels.json``.

    Returns:
        The catalogue built by ``catalogue_from_config``.
    """
    return catalogue_from_config(load_labels_config(get_labels_config_path()))
