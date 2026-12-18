"""Hub settings: ``hub.json`` with defaults and durable writes.

Every write fsyncs a temp file before ``os.replace``. Before each write the
last readable ``hub.json`` is kept as ``hub.json.bak``; an unreadable one is
copied to ``hub.json.corrupt-<YYYYmmdd-HHMMSS>``. An unreadable ``hub.json``
is loaded from ``hub.json.bak`` when that is readable, else from defaults;
``SettingsStore.load_problem`` records which.

Leaf module: imports nothing from ``hub.core``. Each feature owns one
top-level key; keys the code does not know survive a save.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

from mcp_coder.utils.user_app_data import get_user_app_data_dir

logger = logging.getLogger(__name__)

DEFAULTS: Mapping[str, Any] = {
    "view_mode": "active",
    "filters": {
        "show_bot": True,
        "show_human": True,
        "show_unassigned": True,
        "show_favourites": True,
    },
    "launch": {"interactive": False, "bot": False},
    "repos": {"*": {"show": True, "interactive": True, "bot": True}},
    "log": {"level": "INFO"},
    "tray": {"close_to_tray": True},
    "favourites": {"local": []},
    "ui": {"theme": "system"},
    "prs": {"unlinked": "all", "comments_handled": {}},
    "view": {"extra_labels": []},
}

SETTINGS_VERSION_KEY = "settings_version"
SETTINGS_VERSION = 2
"""``hub.json`` format version; a file without it predates the launch defaults."""

_LAUNCH_KEYS = ("bot", "interactive")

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

    def saved(self, path: str) -> Any:
        """Return the value saved at a dotted path, without ``DEFAULTS``.

        Returns:
            The saved value; ``None`` when nothing is saved at ``path``.
        """
        found = _walk(self.data, path.split("."))
        return None if found is _MISSING else found


@dataclass(frozen=True)
class SettingsLoadProblem:
    """Why the settings did not come from a readable ``hub.json``.

    ``restored``: loaded from ``hub.json.bak``; ``defaults``: no readable
    backup either, so ``DEFAULTS`` apply.
    """

    kind: Literal["restored", "defaults"]
    file: Path
    error: str
    backup_time: datetime | None

    def text(self) -> str:
        """Return the one-line footer / log text."""
        if self.kind == "restored":
            if self.backup_time is None:
                return "Hub settings were unreadable — restored from backup"
            return (
                "Hub settings were unreadable — restored from backup of "
                f"{self.backup_time:%Y-%m-%d %H:%M}"
            )
        return (
            "Hub settings were unreadable — defaults loaded; "
            "Launch bot and Launch interactive are off"
        )

    def details(self) -> str:
        """Return the multi-line tooltip: file names and error."""
        lines = [f"Unreadable: {self.file} ({self.error})"]
        if self.kind == "restored":
            saved = (
                ""
                if self.backup_time is None
                else f", saved {self.backup_time:%Y-%m-%d %H:%M}"
            )
            lines.append(f"Loaded from {self.file.name}.bak{saved}")
        lines.append(
            f"The unreadable file is kept as {self.file.name}.corrupt-<time> "
            "on the next save."
        )
        return "\n".join(lines)


def default_settings_path() -> Path:
    """Return the user's ``hub.json`` path."""
    return get_user_app_data_dir("mcp_coder") / "hub.json"


def _read_object(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Read ``path`` as a JSON object.

    A ``PermissionError`` (a writer replacing the file on Windows) is retried
    once.

    Returns:
        ``(data, None)`` for a readable JSON object, ``(None, None)`` when
        ``path`` is missing, ``(None, error)`` when it is unreadable (this
        includes zero-byte and all-NUL files).
    """
    if not path.exists():
        return None, None
    try:
        try:
            text = path.read_text(encoding="utf-8")
        except PermissionError:
            time.sleep(_REPLACE_RETRY_DELAY)
            text = path.read_text(encoding="utf-8")
        loaded = json.loads(text)
    except (OSError, ValueError) as exc:
        return None, str(exc)
    if not isinstance(loaded, dict):
        return None, "not a JSON object"
    return loaded, None


def _write_durable(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` via a fsynced temp file and ``os.replace``.

    The fsync before the replace keeps a crash from leaving ``path`` with its
    new size but zero-filled data. A ``PermissionError`` on the replace (a
    reader holding the file on Windows) is retried once. Failures log a
    warning and are not raised, so a failed ``.bak`` write never stops the
    ``hub.json`` write that follows it.
    """
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        logger.warning("Could not write hub settings %s: %s", tmp, exc)
        tmp.unlink(missing_ok=True)
        return
    try:
        try:
            os.replace(tmp, path)
        except PermissionError:
            time.sleep(_REPLACE_RETRY_DELAY)
            os.replace(tmp, path)
    except OSError as exc:
        logger.warning("Could not save hub settings %s: %s", path, exc)
        tmp.unlink(missing_ok=True)


def _copy_corrupt(path: Path) -> None:
    """Copy an unreadable ``path`` to ``<name>.corrupt-<YYYYmmdd-HHMMSS>``."""
    target = path.with_name(f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
    try:
        shutil.copy2(path, target)
    except OSError as exc:
        logger.warning("Could not copy corrupt hub settings %s: %s", path, exc)


def _write_file(path: Path, text: str) -> None:
    """Keep the current ``path`` as a backup, then write ``text`` durably.

    A readable ``path`` becomes ``<name>.bak``; an unreadable one is copied to
    ``<name>.corrupt-<ts>`` and the existing ``.bak`` is left alone.
    """
    data, error = _read_object(path)
    if data is not None:
        _write_durable(path.with_name(path.name + ".bak"), json.dumps(data, indent=2))
    elif error is not None:
        _copy_corrupt(path)
    _write_durable(path, text)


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
        self._thread: threading.Thread | None = None
        self._dirty = False
        self._writing = False
        self._closing = False
        self._load_problem: SettingsLoadProblem | None = None
        self._needs_migration = False
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        """Load ``hub.json``, falling back to ``hub.json.bak``, then to defaults.

        A missing ``hub.json`` is a fresh install: no record, even with a
        ``.bak``. An unreadable one sets ``_load_problem``. Logs at DEBUG
        only: the hub's handlers are not attached yet, so the WARNING is
        emitted later by ``log_load_problem``. Writes nothing.

        Data read from ``hub.json`` or ``hub.json.bak`` without
        ``SETTINGS_VERSION_KEY`` is marked for ``migrate_launch_defaults``;
        a fresh install or a reset to defaults starts with the marker.

        Returns:
            The loaded settings data; ``{SETTINGS_VERSION_KEY: SETTINGS_VERSION}``
            when defaults apply.
        """
        fresh: dict[str, Any] = {SETTINGS_VERSION_KEY: SETTINGS_VERSION}
        data, error = _read_object(self._path)
        if data is not None:
            self._needs_migration = SETTINGS_VERSION_KEY not in data
            return data
        if error is None:
            return fresh
        bak = self._path.with_name(self._path.name + ".bak")
        bak_data, bak_error = _read_object(bak)
        if bak_data is not None:
            try:
                backup_time: datetime | None = datetime.fromtimestamp(
                    bak.stat().st_mtime
                ).astimezone()
            except OSError:
                backup_time = None
            self._load_problem = SettingsLoadProblem(
                "restored", self._path, error, backup_time
            )
            logger.debug(
                "Unreadable hub settings %s (%s), restored from %s",
                self._path,
                error,
                bak,
            )
            self._needs_migration = SETTINGS_VERSION_KEY not in bak_data
            return bak_data
        self._load_problem = SettingsLoadProblem(
            "defaults",
            self._path,
            f"{error}; backup {bak.name}: {bak_error or 'missing'}",
            None,
        )
        logger.debug(
            "Unreadable hub settings %s, using defaults: %s",
            self._path,
            self._load_problem.error,
        )
        return fresh

    @property
    def load_problem(self) -> SettingsLoadProblem | None:
        """Why the settings were not loaded from ``hub.json``; ``None`` if they were."""
        return self._load_problem

    def log_load_problem(self, log: logging.Logger | None = None) -> None:
        """Log the load problem as one WARNING on ``log``; no-op without one.

        Args:
            log: The logger to use; this module's logger when ``None``.
        """
        problem = self._load_problem
        if problem is not None:
            (log or logger).warning("%s\n%s", problem.text(), problem.details())

    def migrate_launch_defaults(self, names: Iterable[str]) -> tuple[str, ...]:
        """Save ``false`` for ``bot`` / ``interactive`` of repos without a value.

        Runs once, only for a ``hub.json`` read without the version marker;
        the marker is set in the same save. Explicit values stay as they are.

        Returns:
            The repo names that got at least one new ``false``; ``()`` when
            no migration was due.
        """
        changed: list[str] = []
        with self._lock:
            if not self._needs_migration:
                return ()
            self._needs_migration = False
            repos = self._data.get("repos")
            if not isinstance(repos, dict):
                repos = {}
            for name in names:
                entry = repos.get(name)
                if not isinstance(entry, dict):
                    entry = {}
                    repos[name] = entry
                added = False
                for key in _LAUNCH_KEYS:
                    if key not in entry:
                        entry[key] = False
                        added = True
                if added:
                    changed.append(name)
            self._data["repos"] = repos
            self._data[SETTINGS_VERSION_KEY] = SETTINGS_VERSION
            self._persist_locked()
        return tuple(changed)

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
            self._persist_locked()
            callback = self._callback
        if notify and callback is not None:
            callback(path, old, new)

    def _persist_locked(self) -> None:
        """Save now, or hand the save to the writer thread. Holds the lock."""
        if self._thread is not None:
            self._dirty = True
            self._lock.notify_all()
        else:
            self._save()

    def _save(self) -> None:
        """Write synchronously; on failure keep the in-memory values. Holds the lock."""
        _write_file(self._path, json.dumps(self._data, indent=2))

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
                self._dirty = False
                self._writing = True
            try:
                _write_file(self._path, text)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("Hub settings writer: write failed")
            finally:
                with self._lock:
                    self._writing = False
                    self._lock.notify_all()


class MemorySettingsStore(SettingsStore):
    """Loads ``hub.json`` once; every change stays in memory, no file is written.

    Used by the headless watch engine (D-31): a watch never overwrites
    settings changed in a running hub window. ``update``,
    ``migrate_launch_defaults`` and ``close`` reach the disk only through
    ``_persist_locked`` and the writer thread, both disabled here.
    """

    def _persist_locked(self) -> None:
        """Keep the change in memory only."""

    def start_writer(self) -> None:
        """Start no writer thread."""
