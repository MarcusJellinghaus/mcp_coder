"""The typed, read-only label model of the bundled ``labels.json``.

This module is the only reader of ``mcp_coder/config/labels.json``:

- ``load_label_catalogue()`` — the accessor: reads, validates and builds the
  bundled file once per process. The only way production code gets labels.
- ``catalogue_from_config(config)`` — the builder: validates a raw dict
  strictly (``ValueError`` on any broken rule), then builds a
  ``LabelCatalogue``. For tests and this package.
- ``LabelCatalogue`` / ``StatusInfo`` / ``IgnoreLabel`` / ``HubLabel`` — the
  model: frozen dataclasses, read-only mappings and tuples.
- ``is_status_label`` / ``status_labels`` / ``non_status_labels`` — the
  ``status-`` prefix rule.

    labels = load_label_catalogue()
    labels.status("status-01:created")
"""

import functools
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, cast

from mcp_coder.config.workflow_mapping import STEP_OF_LABEL

Category = Literal["human_action", "bot_pickup", "bot_busy"]
CATEGORIES: tuple[Category, ...] = ("human_action", "bot_pickup", "bot_busy")

BOT_CATEGORIES: frozenset[Category] = frozenset({"bot_pickup", "bot_busy"})
"""Categories where the bots own the issue."""

# (current, promotes_to, promotes_to_when_blocked)
Promotion = tuple[str, str, str | None]

AttentionLevel = Literal["yellow", "red", "dark_red"]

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


@dataclass(frozen=True)
class IgnoreLabel:
    """One ignore_labels entry from labels.json."""

    name: str
    color: str
    description: str
    epic: bool = False
    ignore_status: bool = False


@dataclass(frozen=True)
class HubLabel:
    """One hub_labels entry: a display marker, created by define-labels when missing."""

    name: str
    color: str
    description: str
    pinned: bool = False


_REQUIRED_STR_FIELDS = ("internal_id", "name", "color", "description", "category")
_OPTIONAL_BOOL_FIELDS = ("default", "failure", "bots_follow_up")
_OPTIONAL_STR_FIELDS = ("promotes_to", "promotes_to_when_blocked")


def _label_ref(label: Mapping[str, Any], index: int) -> str:
    """Name a label in an error message.

    Returns:
        ``'<internal_id>'``, else ``'<name>'``, else ``at index N``.
    """
    for key in ("internal_id", "name"):
        value = label.get(key)
        if isinstance(value, str):
            return f"'{value}'"
    return f"at index {index}"


def _validate_workflow_entry(label: Mapping[str, Any], ref: str) -> None:
    """Check the field types of one workflow label.

    Raises:
        ValueError: naming the label and the field.
    """
    for key in _REQUIRED_STR_FIELDS:
        if key not in label:
            raise ValueError(f"Label {ref} is missing: {key}")
        if not isinstance(label[key], str):
            raise ValueError(f"Label {ref}: {key} must be a string")
    if label["category"] not in CATEGORIES:
        raise ValueError(
            f"Label {ref}: category '{label['category']}' must be one of "
            f"{', '.join(CATEGORIES)}"
        )
    for key in _OPTIONAL_BOOL_FIELDS:
        if key in label and not isinstance(label[key], bool):
            raise ValueError(f"Label {ref}: {key} must be true or false")
    # Checked here so a non-hashable value never reaches _validate_promotions.
    for key in _OPTIONAL_STR_FIELDS:
        if key in label and not isinstance(label[key], str):
            raise ValueError(f"Label {ref}: {key} must be a string")
    if "stale_timeout_minutes" in label:
        timeout = label["stale_timeout_minutes"]
        if isinstance(timeout, bool) or not isinstance(timeout, int):
            raise ValueError(f"Label {ref}: stale_timeout_minutes must be an int")
    if "vscodeclaude" in label:
        _validate_vscodeclaude_block(label["vscodeclaude"], ref)


def _validate_vscodeclaude_block(block: Any, ref: str) -> None:
    """Check the field types of a workflow label's ``vscodeclaude`` block.

    Required strings ``emoji``, ``display_name``, ``stage_short``; optional
    ``commands`` (list of str), ``requires_branch`` (bool), ``color`` (str).

    Raises:
        ValueError: naming the label and the field.
    """
    if not isinstance(block, dict):
        raise ValueError(f"Label {ref}: vscodeclaude must be an object")
    for key in ("emoji", "display_name", "stage_short"):
        if key not in block:
            raise ValueError(f"Label {ref} is missing: vscodeclaude.{key}")
        if not isinstance(block[key], str):
            raise ValueError(f"Label {ref}: vscodeclaude.{key} must be a string")
    commands = block.get("commands", [])
    if not isinstance(commands, list) or not all(
        isinstance(command, str) for command in commands
    ):
        raise ValueError(
            f"Label {ref}: vscodeclaude.commands must be a list of strings"
        )
    if not isinstance(block.get("requires_branch", False), bool):
        raise ValueError(
            f"Label {ref}: vscodeclaude.requires_branch must be true or false"
        )
    if "color" in block and not isinstance(block["color"], str):
        raise ValueError(f"Label {ref}: vscodeclaude.color must be a string")


def _validate_shape(config: Mapping[str, Any]) -> None:
    """Check container and field types so no later check raises ``KeyError``.

    Raises:
        ValueError: naming the label (internal_id, else name, else index)
            and the field.
    """
    labels = config.get("workflow_labels")
    if not isinstance(labels, list):
        raise ValueError("'workflow_labels' must be a list")
    for key in ("ignore_labels", "hub_labels"):
        if key in config and not isinstance(config[key], list):
            raise ValueError(f"'{key}' must be a list")
    names: set[str] = set()
    ids: set[str] = set()
    for index, label in enumerate(labels):
        if not isinstance(label, dict):
            raise ValueError(f"Label at index {index} must be an object")
        _validate_workflow_entry(label, _label_ref(label, index))
        if label["name"] in names:
            raise ValueError(f"Duplicate label name '{label['name']}'")
        if label["internal_id"] in ids:
            raise ValueError(f"Duplicate label internal_id '{label['internal_id']}'")
        names.add(label["name"])
        ids.add(label["internal_id"])
    for kind, key in (("Ignore label", "ignore_labels"), ("Hub label", "hub_labels")):
        for index, entry in enumerate(config.get(key, [])):
            if not isinstance(entry, dict):
                raise ValueError(f"{kind} at index {index} must be an object")
            for field_name in ("name", "color", "description"):
                if field_name in entry and not isinstance(entry[field_name], str):
                    raise ValueError(
                        f"{kind} {_label_ref(entry, index)}: {field_name} "
                        f"must be a string"
                    )


def validate_labels_config(labels_config: Mapping[str, Any]) -> None:
    """Validate label config constraints. Raises ValueError on problems.

    Field and container types are checked first (``_validate_shape``), so a
    broken entry raises ``ValueError``, never ``KeyError``.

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
    _validate_shape(labels_config)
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


def _read_labels_file(source: Path | Traversable) -> dict[str, Any]:
    """Read a labels file as a raw dict; no validation beyond the top-level key.

    Args:
        source: A plain Path (tests) or the bundled Traversable resource.

    Returns:
        The parsed JSON object; invalid JSON raises ``json.JSONDecodeError``.

    Raises:
        FileNotFoundError: If a Path-based file doesn't exist.
        ValueError: If ``workflow_labels`` is missing.
    """
    if isinstance(source, Path) and not source.exists():
        raise FileNotFoundError(f"Label configuration not found: {source}")
    config: dict[str, Any] = json.loads(source.read_text(encoding="utf-8"))

    # Validate required keys
    if "workflow_labels" not in config:
        raise ValueError("Configuration missing required key: 'workflow_labels'")

    return config


@dataclass(frozen=True)
class VSCodeClaude:
    """The vscodeclaude block of a workflow label."""

    emoji: str
    display_name: str
    stage_short: str
    # vscodeclaude.commands, in file order
    commands: tuple[str, ...] = ()
    # vscodeclaude.requires_branch: a session needs a linked branch
    requires_branch: bool = False


@dataclass(frozen=True)
class StatusInfo:
    """One workflow (``status-*``) label of the catalogue."""

    name: str
    internal_id: str
    short: str
    color: str
    description: str
    category: Category
    default: bool
    attention: AttentionLevel | None = None
    # labels.json "failure": true
    failure: bool = False
    # First vscodeclaude.commands entry; for bot statuses, the STEP_OF_LABEL workflow
    step: str | None = None
    # labels.json "flow": workflow position; None when the label has none
    flow: int | None = None
    # labels.json "bots_follow_up": bots keep acting on a human-action label
    bots_follow_up: bool = False
    # labels.json "promotes_to": label name /approve moves to; None when unset
    promotes_to: str | None = None
    # labels.json "promotes_to_when_blocked": /approve target while a blocker is open
    promotes_to_when_blocked: str | None = None
    # labels.json "stale_timeout_minutes": bot_busy staleness threshold
    stale_timeout_minutes: int | None = None
    # labels.json "vscodeclaude" block; None when the label has none
    vscodeclaude: VSCodeClaude | None = None

    @property
    def commands(self) -> tuple[str, ...]:
        """The vscodeclaude commands in file order; ``()`` without the block."""
        return self.vscodeclaude.commands if self.vscodeclaude is not None else ()

    @property
    def session_eligible(self) -> bool:
        """Whether a VSCodeClaude session can start here (non-empty commands)."""
        return bool(self.commands)


@dataclass(frozen=True)
class LabelCatalogue:
    """Workflow labels by name, the default status, ignore and hub labels.

    Read-only: the mappings are ``MappingProxyType``, the collections tuples
    and frozensets.
    """

    # labels.json order
    statuses: Mapping[str, StatusInfo]
    # Name of the single ``"default": true`` label
    default_status: str
    # labels.json order; names in configured case
    ignore_labels: tuple[IgnoreLabel, ...]
    # labels.json order; names in configured case
    hub_labels: tuple[HubLabel, ...] = ()

    @property
    def favourite_labels(self) -> frozenset[str]:
        """Casefolded names of the hub labels with ``"pinned": true``."""
        return frozenset(h.name.casefold() for h in self.hub_labels if h.pinned)

    def status(self, name: str) -> StatusInfo | None:
        """Return the workflow label with this name; ``None`` if unknown."""
        return self.statuses.get(name)

    def vscodeclaude(self, name: str) -> VSCodeClaude | None:
        """Return the vscodeclaude block of status ``name``.

        ``None`` when the status is unknown or has no block.
        """
        info = self.status(name)
        return info.vscodeclaude if info is not None else None

    def by_id(self, internal_id: str) -> StatusInfo:
        """Return the workflow label with this internal id.

        Raises:
            KeyError: If no workflow label has ``internal_id``.
        """
        for info in self.statuses.values():
            if info.internal_id == internal_id:
                return info
        raise KeyError(internal_id)

    def only_label_in(self, category: Category, labels: Iterable[str]) -> str | None:
        """Return the issue's single label of ``category``; None for none or several."""
        found = {
            label
            for label in labels
            if (info := self.status(label)) is not None and info.category == category
        }
        return next(iter(found)) if len(found) == 1 else None

    def promotions(self) -> tuple[Promotion, ...]:
        """Every workflow label with promotes_to, in file order.

        Returns:
            ``(current, promotes_to, promotes_to_when_blocked or None)`` each.
        """
        return tuple(
            (info.name, info.promotes_to, info.promotes_to_when_blocked)
            for info in self.statuses.values()
            if info.promotes_to is not None
        )

    def ignore_label(self, name: str) -> IgnoreLabel | None:
        """Return the ignore label matching ``name``, ignoring case (``lower()``).

        The returned spec keeps the configured spelling; ``None`` if no match.
        """
        key = name.lower()
        return next(
            (spec for spec in self.ignore_labels if spec.name.lower() == key), None
        )

    def ignore_labels_on(self, labels: Iterable[str]) -> tuple[str, ...]:
        """Return the ignore labels among ``labels``, in issue order, as written."""
        return tuple(label for label in labels if self.ignore_label(label) is not None)

    def has_epic_label(self, labels: Iterable[str]) -> bool:
        """Return whether any of ``labels`` is an ignore label with ``"epic": true``."""
        return any(
            (spec := self.ignore_label(label)) is not None and spec.epic
            for label in labels
        )

    def ignore_status_label(self, labels: Iterable[str]) -> IgnoreLabel | None:
        """Return the issue's first ``ignore_status`` label in ``labels.json`` order.

        ``name`` is the label as written on the issue; ``None`` without one.
        """
        on_issue = {label.lower(): label for label in labels}
        for spec in self.ignore_labels:
            key = spec.name.lower()
            if spec.ignore_status and key in on_issue:
                return replace(spec, name=on_issue[key])
        return None


def _short_name(name: str) -> str:
    """Return the status prefix, e.g. ``"01"`` for ``status-01:created``."""
    return name.split(":")[0].removeprefix("status-")


def _status_info(entry: Mapping[str, Any]) -> StatusInfo:
    """Build one status from a workflow entry that passed validation.

    Returns:
        The entry as ``StatusInfo``; ``step`` is the first command, else the
        ``STEP_OF_LABEL`` workflow.
    """
    name: str = entry["name"]
    block = entry.get("vscodeclaude")
    vscodeclaude = (
        None
        if block is None
        else VSCodeClaude(
            emoji=block["emoji"],
            display_name=block["display_name"],
            stage_short=block["stage_short"],
            commands=tuple(block.get("commands", ())),
            requires_branch=block.get("requires_branch", False),
        )
    )
    commands = vscodeclaude.commands if vscodeclaude is not None else ()
    step = commands[0] if commands else STEP_OF_LABEL.get(name)
    return StatusInfo(
        name=name,
        internal_id=entry["internal_id"],
        short=_short_name(name),
        color=entry["color"],
        description=entry["description"],
        category=cast(Category, entry["category"]),
        default=entry.get("default", False),
        attention=cast(AttentionLevel | None, entry.get("attention")),
        failure=entry.get("failure", False),
        step=step,
        flow=entry.get("flow"),
        bots_follow_up=entry.get("bots_follow_up", False),
        promotes_to=entry.get("promotes_to"),
        promotes_to_when_blocked=entry.get("promotes_to_when_blocked"),
        stale_timeout_minutes=entry.get("stale_timeout_minutes"),
        vscodeclaude=vscodeclaude,
    )


def catalogue_from_config(config: Mapping[str, Any]) -> LabelCatalogue:
    """Validate ``config`` (ValueError on any broken rule), then build the catalogue.

    Returns:
        The ``workflow_labels`` entries by name, the ``default: true`` label's
        name, and the ignore and hub labels in file order. A rule of
        ``validate_labels_config`` broken raises its ``ValueError`` instead.
    """
    validate_labels_config(config)
    statuses = {
        info.name: info
        for info in (_status_info(entry) for entry in config["workflow_labels"])
    }
    default_status = next(info.name for info in statuses.values() if info.default)
    return LabelCatalogue(
        statuses=MappingProxyType(statuses),
        default_status=default_status,
        ignore_labels=tuple(
            IgnoreLabel(
                name=label["name"],
                color=label["color"],
                description=label["description"],
                epic=label.get("epic", False),
                ignore_status=label.get("ignore_status", False),
            )
            for label in config.get("ignore_labels", [])
        ),
        hub_labels=tuple(
            HubLabel(
                name=label["name"],
                color=label["color"],
                description=label["description"],
                pinned=label.get("pinned", False),
            )
            for label in config.get("hub_labels", [])
        ),
    )


@functools.cache
def load_label_catalogue() -> LabelCatalogue:
    """Return the bundled catalogue; read once per process, read-only.

    Returns:
        The catalogue built by ``catalogue_from_config``; a bundled file that
        breaks a rule raises its ``ValueError`` instead.
    """
    return catalogue_from_config(
        _read_labels_file(resources.files("mcp_coder.config") / "labels.json")
    )
