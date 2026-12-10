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
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from mcp_coder.utils.user_app_data import get_user_app_data_dir

logger = logging.getLogger(__name__)

SETTINGS_VERSION = 2

DEFAULTS: Mapping[str, Any] = {
    "view_mode": "active",
    "filters": {"show_bot": True, "show_human": True, "show_unassigned": True},
    "launch": {"interactive": False, "bot": False},
    "repos": {"*": {"show": True, "interactive": True, "bot": True}},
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


def _write_file(path: Path, text: str, backup_corrupt: bool) -> None:
    """Write ``text`` to ``path`` atomically; on failure log a warning.

    With ``backup_corrupt`` an existing ``path`` is first moved to
    ``<name>.bak``. A ``PermissionError`` on the final replace (a reader
    holding the file on Windows) is retried once.
    """
    if backup_corrupt and path.exists():
        try:
            os.replace(path, path.with_name(path.name + ".bak"))
        except OSError as exc:
            logger.warning("Could not back up corrupt %s: %s", path, exc)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text, encoding="utf-8")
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


class SettingsStore:
    """The one writer of ``hub.json``; thread-safe.

    Without a writer thread ``update`` writes the file synchronously. After
    ``start_writer`` the ``hub-settings`` daemon thread writes it: ``update``
    only changes memory, the thread saves the latest full state, so updates
    in quick succession coalesce into fewer writes. Readers never wait for
    the disk.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Condition()
        self._callback: ChangeCallback | None = None
        self._corrupt = False
        self._load_warning: str | None = None
        self._existed_on_load = False
        self._thread: threading.Thread | None = None
        self._dirty = False
        self._writing = False
        self._closing = False
        self._data: dict[str, Any] = self._load()

    @property
    def load_warning(self) -> str | None:
        """Warning recorded when ``hub.json`` was unreadable or invalid on load."""
        return self._load_warning

    def _load(self) -> dict[str, Any]:
        if not self._path.exists():
            return {"settings_version": SETTINGS_VERSION}
        try:
            loaded = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            msg = f"Unreadable hub settings {self._path}, using defaults: {exc}"
            logger.warning(msg)
            self._load_warning = msg
            self._corrupt = True
            return {"settings_version": SETTINGS_VERSION}
        if not isinstance(loaded, dict):
            msg = f"Hub settings {self._path} is not a JSON object, using defaults"
            logger.warning(msg)
            self._load_warning = msg
            self._corrupt = True
            return {"settings_version": SETTINGS_VERSION}
        self._existed_on_load = True
        return loaded

    def migrate_repo_defaults(self, repo_names: Sequence[str]) -> list[str]:
        """Write explicit ``False`` for untouched ``bot``/``interactive`` on v1 ``hub.json``.

        Runs once when an existing ``hub.json`` lacks ``settings_version: 2``.

        Returns:
            The names of repos that received at least one explicit ``False``.
        """
        with self._lock:
            if (
                not self._existed_on_load
                or self._data.get("settings_version", 0) >= SETTINGS_VERSION
            ):
                return []
            repos_dict = self._data.get("repos")
            if not isinstance(repos_dict, dict):
                repos_dict = {}
                self._data["repos"] = repos_dict
            migrated: list[str] = []
            for name in repo_names:
                entry = repos_dict.get(name)
                if not isinstance(entry, dict):
                    entry = {}
                    repos_dict[name] = entry
                changed = False
                for key in ("bot", "interactive"):
                    if key not in entry:
                        entry[key] = False
                        changed = True
                if changed:
                    migrated.append(name)
            self._data["settings_version"] = SETTINGS_VERSION
            if self._thread is not None:
                self._dirty = True
                self._lock.notify_all()
            else:
                self._save()
            return migrated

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
            if self._thread is not None:
                self._dirty = True
                self._lock.notify_all()
            else:
                self._save()
            callback = self._callback
        if notify and callback is not None:
            callback(path, old, new)

    def _save(self) -> None:
        """Write synchronously; on failure keep the in-memory values. Holds the lock."""
        backup = self._corrupt
        self._corrupt = False
        _write_file(self._path, json.dumps(self._data, indent=2), backup)

    # ------------------------------------------------------------------ writer

    def start_writer(self) -> None:
        """Start the ``hub-settings`` daemon writer; no-op if running or closed."""
        with self._lock:
            if self._thread is not None or self._closing:
                return
            self._thread = threading.Thread(
                target=self._run, name="hub-settings", daemon=True
            )
            self._thread.start()

    def flush(self) -> None:
        """Block until every update so far is on disk; no-op without a writer."""
        with self._lock:
            while (
                self._thread is not None
                and self._thread.is_alive()
                and (self._dirty or self._writing)
            ):
                self._lock.wait()

    def close(self) -> None:
        """Flush and end the writer; later updates write synchronously.

        Idempotent; a closed store does not start a writer again.
        """
        self.flush()
        with self._lock:
            self._closing = True
            thread = self._thread
            self._lock.notify_all()
        if thread is not None:
            thread.join()
        with self._lock:
            self._thread = None
            if self._dirty:
                self._dirty = False
                self._save()

    def _run(self) -> None:
        """Write the latest state while updates arrive; return once closing."""
        while True:
            with self._lock:
                while not self._dirty and not self._closing:
                    self._lock.wait()
                if not self._dirty:
                    return
                text = json.dumps(self._data, indent=2)
                backup = self._corrupt
                self._corrupt = False
                self._dirty = False
                self._writing = True
            try:
                _write_file(self._path, text, backup)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("Hub settings writer: write failed")
            finally:
                with self._lock:
                    self._writing = False
                    self._lock.notify_all()
