"""Qt-free toolbar toggles and menu entries; front ends render them."""

from __future__ import annotations

from dataclasses import dataclass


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


TOOLBAR_TOGGLES: list[ToolbarToggle] = []
MENU_ENTRIES: list[MenuEntry] = []
