"""Label configuration loading utilities.

This module provides functions to load and parse GitHub label configurations
from JSON files.

Workflow labels always come from the bundled ``mcp_coder/config/labels.json``:

    labels_config = load_labels_config(get_labels_config_path())
"""

import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any, Literal, TypedDict, cast

from mcp_coder.config.workflow_mapping import STEP_OF_LABEL

logger = logging.getLogger(__name__)

ATTENTION_LEVELS: tuple[str, ...] = ("yellow", "red", "dark_red")

_STATUS_PREFIX = "status-"


def is_status_label(name: str) -> bool:
    """Return whether ``name`` is a workflow label by its ``status-`` prefix.

    A prefix check, case-sensitive; it does not ask whether the label is
    defined in ``labels.json``.
    """
    return name.startswith(_STATUS_PREFIX)


def status_labels(names: Iterable[str]) -> list[str]:
    """Return the ``status-*`` labels of ``names``, in order."""
    return [name for name in names if is_status_label(name)]


def non_status_labels(names: Iterable[str]) -> tuple[str, ...]:
    """Return the labels that are not ``status-*`` labels, in order."""
    return tuple(name for name in names if not is_status_label(name))


class LabelLookups(TypedDict):
    """TypedDict for label lookup data structures."""

    id_to_name: dict[str, str]  # internal_id -> label_name
    all_names: set[str]  # All workflow label names
    name_to_category: dict[str, str]  # label_name -> category
    name_to_id: dict[str, str]  # label_name -> internal_id


@dataclass(frozen=True)
class IgnoreLabel:
    """One ignore_labels entry from labels.json."""

    name: str
    color: str
    description: str
    epic: bool = False
    ignore_status: bool = False


def build_label_lookups(labels_config: dict[str, Any]) -> LabelLookups:
    """Build lookup dictionaries from label configuration.

    Args:
        labels_config: Loaded label configuration from JSON

    Returns:
        LabelLookups TypedDict with all lookup structures
    """
    # Initialize empty data structures
    id_to_name: dict[str, str] = {}
    all_names: set[str] = set()
    name_to_category: dict[str, str] = {}
    name_to_id: dict[str, str] = {}

    # Loop through workflow labels and populate all lookups
    for label in labels_config["workflow_labels"]:
        internal_id = label["internal_id"]
        label_name = label["name"]
        category = label["category"]

        # Populate all lookup structures
        id_to_name[internal_id] = label_name
        all_names.add(label_name)
        name_to_category[label_name] = category
        name_to_id[label_name] = internal_id

    # Return LabelLookups TypedDict
    return LabelLookups(
        id_to_name=id_to_name,
        all_names=all_names,
        name_to_category=name_to_category,
        name_to_id=name_to_id,
    )


def validate_labels_config(labels_config: dict[str, Any]) -> None:
    """Validate label config constraints. Raises ValueError on problems.

    Checks:
    1. Exactly one label has "default": true
    2. Each "promotes_to" / "promotes_to_when_blocked" names an existing
       workflow label
    3. No such target has "failure": true
    4. "promotes_to_when_blocked" is only set together with "promotes_to"
    5. Labels sharing a "promotes_to" share "promotes_to_when_blocked"
    6. Each label name is at most 50 characters (GitHub limit)
    7. Each label description is at most 100 characters (GitHub limit)
    8. Each ignore label has name, color and description
    9. Each ignore-label name/description is within the GitHub limits above
    10. Ignore-label names are unique, compared ignoring case
    11. "attention", when present, is "yellow", "red" or "dark_red"
    12. Hub labels: same checks as ignore labels, flag ``pinned``
    13. "flow", when present, is an int; labels sharing a value all have
        "failure": true
    14. "ignore_status", when present on an ignore label, is a bool
    15. "ignore_status" is rejected on workflow and hub labels

    A missing ``ignore_labels`` or ``hub_labels`` key is valid.

    Raises:
        ValueError: If any label config constraint is violated.
    """
    labels = labels_config["workflow_labels"]

    # Check exactly one default
    defaults = [label for label in labels if label.get("default")]
    if len(defaults) != 1:
        raise ValueError(
            f"Expected exactly one label with 'default': true, found {len(defaults)}"
        )

    _validate_promotions(labels)
    _validate_attention(labels)
    _validate_flow(labels)

    # Check GitHub length limits
    for label in labels:
        if "ignore_status" in label:
            raise ValueError(
                f"Label '{label['internal_id']}': ignore_status is only valid "
                f"on ignore labels"
            )
        name_len = len(label["name"])
        if name_len > 50:
            raise ValueError(
                f"Label '{label['internal_id']}' name is {name_len} characters "
                f"(GitHub limit: 50)"
            )
        desc_len = len(label.get("description", ""))
        if desc_len > 100:
            raise ValueError(
                f"Label '{label['internal_id']}' description is {desc_len} "
                f"characters (GitHub limit: 100)"
            )

    _validate_label_list(labels_config.get("ignore_labels", []))
    _validate_label_list(labels_config.get("hub_labels", []), "Hub label", ("pinned",))


def _validate_promotions(labels: list[dict[str, Any]]) -> None:
    """Check promotes_to / promotes_to_when_blocked on workflow labels.

    Raises:
        ValueError: If a target is unknown or a failure label,
            promotes_to_when_blocked is set without promotes_to, or labels
            sharing a promotes_to differ in promotes_to_when_blocked.
    """
    names = {label["name"]: label for label in labels}
    # promotes_to -> (first label id with it, its promotes_to_when_blocked)
    seen_targets: dict[str, tuple[str, str | None]] = {}
    for label in labels:
        label_id = label["internal_id"]
        to = label.get("promotes_to")
        blocked = label.get("promotes_to_when_blocked")
        if blocked is not None and to is None:
            raise ValueError(
                f"Label '{label_id}': promotes_to_when_blocked requires promotes_to"
            )
        for key, target in (
            ("promotes_to", to),
            ("promotes_to_when_blocked", blocked),
        ):
            if target is None:
                continue
            if target not in names:
                raise ValueError(
                    f"Label '{label_id}': {key} '{target}' is not a workflow label"
                )
            if names[target].get("failure"):
                raise ValueError(
                    f"Label '{label_id}': {key} '{target}' is a failure label"
                )
        if to is None:
            continue
        first_id, first_blocked = seen_targets.setdefault(to, (label_id, blocked))
        if first_blocked != blocked:
            raise ValueError(
                f"Labels '{first_id}' and '{label_id}' share promotes_to '{to}' "
                f"but differ in promotes_to_when_blocked"
            )


def _validate_attention(labels: list[dict[str, Any]]) -> None:
    """Check that ``attention``, when present, is one of ATTENTION_LEVELS.

    Raises:
        ValueError: naming the label's internal_id and the bad value.
    """
    for label in labels:
        value = label.get("attention")
        if value is not None and value not in ATTENTION_LEVELS:
            raise ValueError(
                f"Label '{label['internal_id']}': attention '{value}' must be "
                f"one of {', '.join(ATTENTION_LEVELS)}"
            )


def _validate_flow(labels: list[dict[str, Any]]) -> None:
    """Check ``flow``: an int (not bool); a value is shared only by failure labels.

    Raises:
        ValueError: naming the label id(s) and the value.
    """
    by_value: dict[int, list[dict[str, Any]]] = {}
    for label in labels:
        if "flow" not in label:
            continue
        value = label["flow"]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                f"Label '{label['internal_id']}': flow {value!r} must be an int"
            )
        by_value.setdefault(value, []).append(label)
    for value, group in by_value.items():
        if len(group) > 1 and not all(label.get("failure") for label in group):
            ids = ", ".join(f"'{label['internal_id']}'" for label in group)
            raise ValueError(
                f"Labels {ids} share flow {value}; "
                f"only failure labels may share a value"
            )


def get_label_attention(labels_config: dict[str, Any]) -> dict[str, str]:
    """Return internal_id -> attention level for labels that set ``attention``.

    Entries without an ``internal_id`` are skipped.
    """
    return {
        label["internal_id"]: label["attention"]
        for label in labels_config["workflow_labels"]
        if "attention" in label and "internal_id" in label
    }


def get_promotions(labels_config: dict[str, Any]) -> list[tuple[str, str, str | None]]:
    """Return the /approve promotions of the workflow labels.

    Args:
        labels_config: Loaded label configuration.

    Returns:
        (current, promotes_to, promotes_to_when_blocked or None) for every
        workflow label with promotes_to, in list order.
    """
    return [
        (label["name"], label["promotes_to"], label.get("promotes_to_when_blocked"))
        for label in labels_config["workflow_labels"]
        if "promotes_to" in label
    ]


def _validate_label_list(
    labels: list[dict[str, Any]],
    kind: str = "Ignore label",
    flags: tuple[str, ...] = ("epic", "ignore_status"),
) -> None:
    """Check a label list: required fields, GitHub limits, unique names.

    Used for ``ignore_labels`` (flags ``epic``, ``ignore_status``) and
    ``hub_labels`` (flag ``pinned``). Each flag, when present, must be a
    bool; ``ignore_status`` is rejected on a list whose flags lack it.

    Args:
        labels: The entries to check.
        kind: Label kind named in error messages, e.g. ``"Hub label"``.
        flags: Names of the optional bool fields.

    Raises:
        ValueError: If any entry is invalid.
    """
    seen: set[str] = set()
    for index, label in enumerate(labels):
        ref = f"'{label['name']}'" if "name" in label else f"at index {index}"
        missing = [k for k in ("name", "color", "description") if k not in label]
        if missing:
            raise ValueError(f"{kind} {ref} is missing: {', '.join(missing)}")
        for flag in flags:
            if not isinstance(label.get(flag, False), bool):
                raise ValueError(f"{kind} {ref} {flag} must be true or false")
        if "ignore_status" not in flags and "ignore_status" in label:
            raise ValueError(
                f"{kind} {ref}: ignore_status is only valid on ignore labels"
            )
        name = label["name"]
        if len(name) > 50:
            raise ValueError(
                f"{kind} {ref} name is {len(name)} characters (GitHub limit: 50)"
            )
        desc_len = len(label["description"])
        if desc_len > 100:
            raise ValueError(
                f"{kind} {ref} description is {desc_len} characters (GitHub limit: 100)"
            )
        if name.lower() in seen:
            raise ValueError(
                f"Duplicate {kind.lower()} name '{name}' (case-insensitive)"
            )
        seen.add(name.lower())


def get_ignore_label_names(labels_config: dict[str, Any]) -> list[str]:
    """Return ignore-label names in configured case; [] when the key is absent."""
    return [label["name"] for label in labels_config.get("ignore_labels", [])]


def get_ignore_label_specs(labels_config: dict[str, Any]) -> list[IgnoreLabel]:
    """Return ignore labels as IgnoreLabel objects in file order; [] when absent."""
    return [
        IgnoreLabel(
            name=label["name"],
            color=label["color"],
            description=label["description"],
            epic=label.get("epic", False),
            ignore_status=label.get("ignore_status", False),
        )
        for label in labels_config.get("ignore_labels", [])
    ]


def ignore_labels_by_name(labels_config: dict[str, Any]) -> dict[str, IgnoreLabel]:
    """Return ignore labels keyed by lower-cased name; look up with ``label.lower()``."""
    return {spec.name.lower(): spec for spec in get_ignore_label_specs(labels_config)}


def get_epic_label_names(labels_config: dict[str, Any]) -> list[str]:
    """Return names of ignore labels with ``"epic": true``, in file order."""
    return [spec.name for spec in get_ignore_label_specs(labels_config) if spec.epic]


def get_ignore_status_label_names(labels_config: dict[str, Any]) -> list[str]:
    """Return names of ignore labels with ``"ignore_status": true``, in file order."""
    return [
        spec.name
        for spec in get_ignore_label_specs(labels_config)
        if spec.ignore_status
    ]


def get_favourite_label_names(labels_config: dict[str, Any]) -> list[str]:
    """Return names of hub labels with ``"pinned": true``, in file order.

    Names keep their configured case; [] when ``hub_labels`` is absent.
    """
    return [
        label["name"]
        for label in labels_config.get("hub_labels", [])
        if label.get("pinned", False) is True
    ]


def get_labels_config_path() -> Traversable:
    """Return the bundled labels.json (mcp_coder/config/labels.json)."""
    return resources.files("mcp_coder.config") / "labels.json"


def load_labels_config(config_path: Path | Traversable) -> dict[str, Any]:
    """Load label configuration from JSON file.

    Args:
        config_path: Path or Traversable resource pointing to labels.json:
                     a plain Path (e.g. a test fixture) or the Traversable
                     from get_labels_config_path().

    Returns:
        Dict with 'workflow_labels' and 'ignore_labels' keys

    Raises:
        FileNotFoundError: If a Path-based config file doesn't exist
        ValueError: If required keys are missing
    """
    if isinstance(config_path, Path) and not config_path.exists():
        raise FileNotFoundError(f"Label configuration not found: {config_path}")
    config: dict[str, Any] = json.loads(config_path.read_text(encoding="utf-8"))

    # Validate required keys
    if "workflow_labels" not in config:
        raise ValueError("Configuration missing required key: 'workflow_labels'")

    return config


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


def _short_name(name: str) -> str:
    """Return the status prefix, e.g. ``"01"`` for ``status-01:created``."""
    return name.split(":")[0].removeprefix("status-")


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
        short=_short_name(name),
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
