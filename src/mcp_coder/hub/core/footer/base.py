"""Footer segments: pure renderers of a snapshot."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from ..model import FooterItem, HubSnapshot


def hhmm(when: datetime) -> str:
    """Return ``when`` as local ``HH:MM``."""
    return f"{when.astimezone():%H:%M}"


@dataclass(frozen=True)
class FooterSegment:
    """One footer item; ``render`` returns ``None`` to hide it."""

    id: str
    order: int
    render: Callable[[HubSnapshot], FooterItem | None]
