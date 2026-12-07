"""Hub start options, built from the command line by the front end."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HubOptions:
    """Options fixed for the lifetime of one engine."""

    no_launch: bool = False
    minimized: bool = False
