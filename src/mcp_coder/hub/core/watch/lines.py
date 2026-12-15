"""Pure formatters of the watch's output lines (``docs/hub/watch-contract.md``)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from .options import Entry


def stamped(now: datetime, text: str) -> str:
    """Return ``[HH:MM:SS] text``, the time in local time."""
    return f"[{now.astimezone():%H:%M:%S}] {text}"


def entry_prefix(entry: Entry | None) -> str:
    """Return ``"<name> "``; ``""`` without an entry or for an unnamed one."""
    if entry is None or not entry.name:
        return ""
    return f"{entry.name} "


def listed(at: datetime | None) -> str:
    """Return ``"; listed HH:MM:SS"`` (local time); ``""`` without a listing."""
    if at is None:
        return ""
    return f"; listed {at.astimezone():%H:%M:%S}"


def _joined(text: str) -> str:
    """Return ``text`` with its separator: none before ``;``, else a space."""
    if not text:
        return ""
    return text if text.startswith(";") else f" {text}"


def result_text(name: str, entries: Sequence[Entry], detail: str) -> str:
    """Return ``RESULT: <name>[ <entries>][ <detail>]``.

    Args:
        name: The result name, e.g. ``your-turn``.
        entries: The entries the result names; unnamed ones are left out.
        detail: The detail; one starting with ``;`` follows without a space.

    Returns:
        The line text without time stamp and without ``; listed``.
    """
    names = ",".join(entry.name for entry in entries if entry.name)
    return f"RESULT: {name}{_joined(names)}{_joined(detail)}"


def event_text(name: str, entry: Entry, detail: str) -> str:
    """Return ``EVENT: <name> <entry>[ <detail>]`` (epic mode, without ``; listed``)."""
    return f"EVENT: {name} {entry.name}{_joined(detail)}"
