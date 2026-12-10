"""Qt-free toolbar toggles and menu entries; front ends render them."""

from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass, replace
from typing import Protocol

from .filters import Filters
from .settings import SettingsStore

_FILTERS_PREFIX = "filters."


class ToggleTarget(Protocol):
    """What ``apply_toggle`` needs of an engine: its store and the filter setter."""

    @property
    def settings(self) -> SettingsStore:
        """The ``hub.json`` store."""

    def set_filters(self, filters: Filters) -> Future[None]:
        """Save the filters and re-publish without a poll."""


@dataclass(frozen=True)
class ToolbarToggle:
    """A global checkbox bound to a ``hub.json`` path."""

    id: str
    label: str
    order: int
    key: str
    tooltip: str | None = None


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

TOOLBAR_TOGGLES: list[ToolbarToggle] = [
    ToolbarToggle("show_bot", "Show bot", 10, "filters.show_bot"),
    ToolbarToggle("show_human", "Show human", 20, "filters.show_human"),
    ToolbarToggle("show_unassigned", "Show unassigned", 30, "filters.show_unassigned"),
    ToolbarToggle("show_favourites", "Show favourites", 32, "filters.show_favourites"),
    ToolbarToggle(
        "launch_interactive",
        "Launch interactive",
        35,
        "launch.interactive",
        tooltip="Start, restart and clean up interactive sessions of the enabled repos",
    ),
    ToolbarToggle(
        "launch_bot", "Launch bot", 40, "launch.bot", tooltip=LAUNCH_BOT_TOOLTIP
    ),
]
MENU_ENTRIES: list[MenuEntry] = [
    MenuEntry("View", "refresh", "Refresh", 10, "refresh"),
    MenuEntry("View", "full_refresh", "Full refresh", 20, "full_refresh"),
    MenuEntry("View", "clear_merged", "Clear merged rows", 30, "clear_merged"),
    MenuEntry(
        "View",
        "add_favourite",
        "Add favourite…",
        40,
        "add_favourite_dialog",
        shortcut="Ctrl+Shift+F",
    ),
    MenuEntry("Settings", "repos", "Repos…", 10, "repos"),
    MenuEntry("Settings", "open_config", "Open config", 20, "open_config"),
    MenuEntry("Settings", "run_verify", "Run verify", 30, "run_verify"),
]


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
