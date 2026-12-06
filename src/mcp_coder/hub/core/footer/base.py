"""Footer segments: pure renderers of a snapshot."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..model import FooterItem, HubSnapshot


@dataclass(frozen=True)
class FooterSegment:
    """One footer item; ``render`` returns ``None`` to hide it."""

    id: str
    order: int
    render: Callable[[HubSnapshot], FooterItem | None]
