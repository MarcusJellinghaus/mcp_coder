"""Hub settings: ``hub.json`` with defaults, atomic writes and corrupt-file fallback.

Leaf module: imports nothing from ``hub.core``. Each feature owns one
top-level key; keys the code does not know survive a save.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from mcp_coder.utils.user_app_data import get_user_app_data_dir

logger = logging.getLogger(__name__)

DEFAULTS: Mapping[str, Any] = {
    "view_mode": "active",
    "filters": {"show_bot": True, "show_human": True, "show_unassigned": True},
    "launch": {"interactive": False, "bot": False},
    "repos": {"*": {"show": True, "interactive": False, "bot": False}},
    "log": {"level": "INFO"},
    "tray": {"close_to_tray": True},
}

_MISSING = object()
_REPLACE_RETRY_DELAY = 0.05

ChangeCallback = Callable[[str, Any, Any], None]


def _freeze(value: Any) -> Any:
    """Return a deep copy whose mappings are read-only ``MappingProxyType`` views."""
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    return copy.deepcopy(value)


def _walk(node: Any, parts: list[str]) -> Any:
    """Return the value at ``parts`` below ``node``, or ``_MISSING``."""
    for part in parts:
        if not isinstance(node, Mapping) or part not in node:
            return _MISSING
        node = node[part]
    return node


def _lookup(data: Mapping[str, Any], path: str, default: Any) -> Any:
    """Look up a dotted path in the saved data, then in ``DEFAULTS``.

    Returns:
        The saved value, else the ``DEFAULTS`` value (``repos.<name>.x`` falls
        back to ``repos.*.x``), else ``default``.
    """
    parts = path.split(".")
    found = _walk(data, parts)
    if found is not _MISSING:
        return found
    if parts[0] == "repos" and len(parts) >= 3:
        parts = [parts[0], "*", *parts[2:]]
    found = _walk(DEFAULTS, parts)
    if found is not _MISSING:
        return copy.deepcopy(found)
    return default


@dataclass(frozen=True)
class Settings:
    """Immutable snapshot of the settings values."""

    data: Mapping[str, Any]

    def __post_init__(self) -> None:
        """Replace ``data`` by a read-only deep copy."""
        object.__setattr__(self, "data", _freeze(self.data))

    def get(self, path: str, default: Any = None) -> Any:
        """Return the value at a dotted path (see ``_lookup``)."""
        return _lookup(self.data, path, default)


def default_settings_path() -> Path:
    """Return the user's ``hub.json`` path."""
    return get_user_app_data_dir("mcp_coder") / "hub.json"


class SettingsStore:
    """The one writer of ``hub.json``; thread-safe."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._callback: ChangeCallback | None = None
        self._corrupt = False
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if not self._path.exists():
            return {}
        try:
            loaded = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning(
                "Unreadable hub settings %s, using defaults: %s", self._path, exc
            )
            self._corrupt = True
            return {}
        if not isinstance(loaded, dict):
            logger.warning(
                "Hub settings %s is not a JSON object, using defaults", self._path
            )
            self._corrupt = True
            return {}
        return loaded

    def get(self, path: str, default: Any = None) -> Any:
        """Return the current value at a dotted path (see ``Settings.get``)."""
        with self._lock:
            return copy.deepcopy(_lookup(self._data, path, default))

    def snapshot(self) -> Settings:
        """Return an immutable snapshot of the current values."""
        with self._lock:
            return Settings(self._data)

    def set_on_change(self, callback: ChangeCallback | None) -> None:
        """Set the one change callback, called as ``callback(path, old, new)``."""
        with self._lock:
            self._callback = callback

    def update(
        self, path: str, fn: Callable[[Any], Any], *, notify: bool = True
    ) -> None:
        """Set the value at ``path`` to ``fn(old)`` and save."""
        with self._lock:
            old = copy.deepcopy(_lookup(self._data, path, None))
            new = fn(copy.deepcopy(old))
            parts = path.split(".")
            node = self._data
            for part in parts[:-1]:
                child = node.get(part)
                if not isinstance(child, dict):
                    child = {}
                    node[part] = child
                node = child
            node[parts[-1]] = copy.deepcopy(new)
            self._save()
            callback = self._callback
        if notify and callback is not None:
            callback(path, old, new)

    def _save(self) -> None:
        """Write atomically; on failure log a warning and keep the in-memory values."""
        path = self._path
        if self._corrupt and path.exists():
            try:
                os.replace(path, path.with_name(path.name + ".bak"))
            except OSError as exc:
                logger.warning("Could not back up corrupt %s: %s", path, exc)
        self._corrupt = False
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        except OSError as exc:
            logger.warning("Could not write hub settings %s: %s", tmp, exc)
            tmp.unlink(missing_ok=True)
            return
        try:
            os.replace(tmp, path)
        except PermissionError:
            time.sleep(_REPLACE_RETRY_DELAY)
            try:
                os.replace(tmp, path)
            except PermissionError as exc:
                logger.warning("Could not save hub settings %s: %s", path, exc)
                tmp.unlink(missing_ok=True)
