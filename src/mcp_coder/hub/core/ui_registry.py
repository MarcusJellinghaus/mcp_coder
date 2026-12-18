"""Qt-free toolbar toggles and menu entries; front ends render them."""

from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass, replace
from typing import Literal, Protocol

from .filters import Filters
from .settings import SettingsStore

_FILTERS_PREFIX = "filters."

ToggleKind = Literal["filter", "switch"]
"""How a toggle shows its state.

``filter``: ✓ / ✗ before the label; ``switch``: ``ON`` / ``OFF`` after it.
"""


class ToggleTarget(Protocol):
    """What ``apply_toggle`` needs of an engine: its store and the filter setter."""

    @property
    def settings(self) -> SettingsStore:
        """The ``hub.json`` store."""

    def set_filters(self, filters: Filters) -> Future[None]:
        """Save the filters and re-publish without a poll."""


@dataclass(frozen=True)
class ToolbarToggle:
    """A global checkable button bound to a ``hub.json`` path.

    ``group`` names the labelled toolbar group the button is shown in;
    ``None`` for an unlabelled group.
    """

    id: str
    label: str
    order: int
    key: str
    tooltip: str | None = None
    kind: ToggleKind = "filter"
    group: str | None = None


@dataclass(frozen=True)
class MenuEntry:
    """A menu item that runs a registered action.

    ``shortcut`` is Qt key sequence text (e.g. ``"Ctrl+Shift+F"``); ``None``
    for no shortcut.
    """

    menu: str
    id: str
    label: str
    order: int
    action_id: str
    shortcut: str | None = None


LAUNCH_BOT_TOOLTIP = (
    "Dispatch bot workflows to Jenkins for the enabled repos, as "
    "`mcp-coder coordinator --all` does. A scheduled coordinator job still "
    "dispatches every configured repo: turning a repo off here doesn't stop it."
)

SHOW_BOT_TOOLTIP = (
    "Bot: rows waiting for or run by the bot. Off hides them "
    "(pinned and starred rows stay while View → Pinned & starred group is on). "
    "Rows without a category (PR rows, ignore_status rows) are never hidden by Show."
)
SHOW_HUMAN_TOOLTIP = (
    "Human: rows waiting for a human step. Off hides them "
    "(pinned and starred rows stay while View → Pinned & starred group is on). "
    "Rows without a category (PR rows, ignore_status rows) are never hidden by Show."
)
SHOW_UNASSIGNED_TOOLTIP = (
    "Unassigned: rows past status-01 with nobody assigned (red rows stay visible). "
    "Off hides them "
    "(pinned and starred rows stay while View → Pinned & starred group is on). "
    "Rows without a category (PR rows, ignore_status rows) are never hidden by Show."
)

TOOLBAR_TOGGLES: list[ToolbarToggle] = [
    ToolbarToggle(
        "show_bot",
        "Bot",
        10,
        "filters.show_bot",
        tooltip=SHOW_BOT_TOOLTIP,
        group="Show",
    ),
    ToolbarToggle(
        "show_human",
        "Human",
        20,
        "filters.show_human",
        tooltip=SHOW_HUMAN_TOOLTIP,
        group="Show",
    ),
    ToolbarToggle(
        "show_unassigned",
        "Unassigned",
        30,
        "filters.show_unassigned",
        tooltip=SHOW_UNASSIGNED_TOOLTIP,
        group="Show",
    ),
    ToolbarToggle(
        "launch_interactive",
        "Launch interactive",
        35,
        "launch.interactive",
        tooltip="Start, restart and clean up interactive sessions of the enabled repos",
        kind="switch",
        group="Automation",
    ),
    ToolbarToggle(
        "launch_bot",
        "Launch bot",
        40,
        "launch.bot",
        tooltip=LAUNCH_BOT_TOOLTIP,
        kind="switch",
        group="Automation",
    ),
]
MENU_ENTRIES: list[MenuEntry] = [
    MenuEntry("View", "clear_merged", "Clear merged rows", 30, "clear_merged"),
    MenuEntry(
        "View",
        "add_favourite",
        "Star an issue…",
        40,
        "add_favourite_dialog",
        shortcut="Ctrl+Shift+F",
    ),
    MenuEntry("View", "extra_labels", "Label groups…", 45, "extra_labels_dialog"),
    MenuEntry(
        "View", "security_alerts", "Security alerts…", 47, "security_alerts_dialog"
    ),
    MenuEntry("Settings", "repos", "Repos…", 10, "repos"),
    MenuEntry("Settings", "open_config", "Open config", 20, "open_config"),
    MenuEntry("Settings", "run_verify", "Run verify", 30, "run_verify"),
]


def toggle_text(toggle: ToolbarToggle, checked: bool, no_launch: bool) -> str:
    """Return the button text of ``toggle``.

    A filter prefixes its label with ✓ (shown) or ✗ (hidden). A switch
    appends ``ON`` / ``OFF``, or ``OFF (--no-launch)`` when ``--no-launch``
    locks it.
    """
    if toggle.kind == "filter":
        return f"{'✓' if checked else '✗'} {toggle.label}"
    if no_launch:
        return f"{toggle.label}: OFF (--no-launch)"
    return f"{toggle.label}: {'ON' if checked else 'OFF'}"


def apply_toggle(
    target: ToggleTarget, toggle: ToolbarToggle, value: bool
) -> Future[None] | None:
    """Apply a toggle change.

    A ``filters.*`` key goes through ``target.set_filters`` (the filter stage
    re-runs, no poll); any other key is written through ``target.settings``.

    Returns:
        The re-publish future of a filter toggle; ``None`` otherwise.
    """
    if toggle.key.startswith(_FILTERS_PREFIX):
        filters = Filters.from_settings(target.settings.snapshot())
        field_name = toggle.key.removeprefix(_FILTERS_PREFIX)
        return target.set_filters(replace(filters, **{field_name: value}))
    target.settings.update(toggle.key, lambda _old: value)
    return None
