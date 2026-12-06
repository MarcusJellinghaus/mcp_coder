"""Qt-free toolbar toggles and menu entries; front ends render them."""

from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from .filters import Filters

if TYPE_CHECKING:
    from .engine import HubEngine

_FILTERS_PREFIX = "filters."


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
    """A menu item that runs a registered action."""

    menu: str
    id: str
    label: str
    order: int
    action_id: str


TOOLBAR_TOGGLES: list[ToolbarToggle] = [
    ToolbarToggle("show_bot", "Show bot", 10, "filters.show_bot"),
    ToolbarToggle("show_human", "Show human", 20, "filters.show_human"),
    ToolbarToggle("show_unassigned", "Show unassigned", 30, "filters.show_unassigned"),
]
MENU_ENTRIES: list[MenuEntry] = [
    MenuEntry("View", "refresh", "Refresh", 10, "refresh"),
    MenuEntry("View", "full_refresh", "Full refresh", 20, "full_refresh"),
]


def apply_toggle(
    engine: HubEngine, toggle: ToolbarToggle, value: bool
) -> Future[None] | None:
    """Apply a toggle change.

    A ``filters.*`` key goes through ``engine.set_filters`` (the filter stage
    re-runs, no poll); any other key is written through ``engine.settings``.

    Returns:
        The re-publish future of a filter toggle; ``None`` otherwise.
    """
    if toggle.key.startswith(_FILTERS_PREFIX):
        filters = Filters.from_settings(engine.settings.snapshot())
        field_name = toggle.key.removeprefix(_FILTERS_PREFIX)
        return engine.set_filters(replace(filters, **{field_name: value}))
    engine.settings.update(toggle.key, lambda _old: value)
    return None
