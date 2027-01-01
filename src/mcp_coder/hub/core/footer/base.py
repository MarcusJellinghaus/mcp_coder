"""Footer segments: pure renderers of a snapshot."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from ..model import FooterItem, FooterZone, HubSnapshot

NO_REPO_TEXT = "no repo enabled"
"""Footer text of a launch toggle that is on with an empty repo set."""


def hhmm(when: datetime) -> str:
    """Return ``when`` as local ``HH:MM``."""
    return f"{when.astimezone():%H:%M}"


@dataclass(frozen=True)
class FooterSegment:
    """One footer item; ``render`` returns ``None`` to hide it.

    ``zone`` places the item in the footer's left, centre or right zone.
    ``action`` is the registered action id a click on the item runs, unless the
    rendered item sets its own; with neither, the item is display-only.
    """

    id: str
    order: int
    render: Callable[[HubSnapshot], FooterItem | None]
    zone: FooterZone = "left"
    action: str | None = None
