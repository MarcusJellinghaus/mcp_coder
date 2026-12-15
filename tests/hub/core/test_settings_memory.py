"""Tests for ``MemorySettingsStore``: ``hub.json`` is read once, never written."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.settings import MemorySettingsStore


@pytest.fixture(name="folder")
def fixture_folder(tmp_path: Path) -> Path:
    """An empty folder for ``hub.json`` (``tmp_path`` holds other fixtures' files)."""
    folder = tmp_path / "settings"
    folder.mkdir()
    return folder


def _files(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def _settings_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "hub-settings"]


def test_existing_file_is_read_and_never_written(folder: Path) -> None:
    path = folder / "hub.json"
    path.write_text(
        json.dumps(
            {
                "view_mode": "all",
                "repos": {"repo": {"show": False}},
                "custom": {"kept": 1},
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    before_bytes = path.read_bytes()

    store = MemorySettingsStore(path)
    assert store.get("view_mode") == "all"
    assert store.get("repos.repo.show") is False
    assert store.get("custom.kept") == 1

    store.update("view_mode", lambda _old: "active")
    assert store.get("view_mode") == "active"

    assert store.migrate_launch_defaults(["repo"]) == ("repo",)
    assert store.get("repos.repo.bot") is False
    assert store.get("repos.repo.interactive") is False

    threads_before = _settings_threads()
    store.start_writer()
    assert _settings_threads() == threads_before
    store.update("filters.show_bot", lambda _old: False)
    assert store.get("filters.show_bot") is False
    store.flush()
    store.close()

    assert path.read_bytes() == before_bytes
    assert _files(folder) == ["hub.json"]


def test_missing_file_is_not_created(folder: Path) -> None:
    store = MemorySettingsStore(folder / "hub.json")
    store.update("view_mode", lambda _old: "all")
    assert store.get("view_mode") == "all"
    store.close()
    assert not _files(folder)


def test_change_callback_fires_on_update(folder: Path) -> None:
    calls: list[tuple[str, Any, Any]] = []
    store = MemorySettingsStore(folder / "hub.json")
    store.set_on_change(lambda path, old, new: calls.append((path, old, new)))
    store.update("favourites.local", lambda _old: [1])
    assert calls == [("favourites.local", [], [1])]
    store.close()
    assert not _files(folder)
