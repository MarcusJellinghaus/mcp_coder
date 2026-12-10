"""Tests for the ``hub-settings`` writer thread of ``SettingsStore``."""

from __future__ import annotations

import functools
import json
import logging
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from mcp_coder.hub.core import settings as settings_module
from mcp_coder.hub.core.app import build_engine
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import SettingsStore
from mcp_coder.utils import user_config


def _settings_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "hub-settings"]


def _constant(value: int, _old: object) -> int:
    return value


def _saved(path: Path) -> dict[str, object]:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


@pytest.fixture(name="store")
def fixture_store(tmp_path: Path) -> Iterator[SettingsStore]:
    """A store with a running writer, closed after the test."""
    store = SettingsStore(tmp_path / "hub.json")
    store.start_writer()
    try:
        yield store
    finally:
        store.close()


def test_update_is_visible_at_once_and_on_disk_after_flush(
    store: SettingsStore, tmp_path: Path
) -> None:
    store.update("view_mode", lambda _old: "all")
    assert store.get("view_mode") == "all"
    store.flush()
    assert _saved(tmp_path / "hub.json")["view_mode"] == "all"


def test_many_updates_coalesce_and_the_last_state_wins(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    real_write = settings_module._write_file
    release = threading.Event()
    writes: list[str] = []

    def slow_write(path: Path, text: str) -> None:
        release.wait(5)
        writes.append(text)
        real_write(path, text)

    monkeypatch.setattr(settings_module, "_write_file", slow_write)
    store = SettingsStore(tmp_path / "hub.json")
    store.start_writer()
    try:
        for value in range(50):
            store.update("counter", functools.partial(_constant, value))
        release.set()
        store.flush()
        assert _saved(tmp_path / "hub.json")["counter"] == 49
        assert len(writes) < 50
    finally:
        store.close()


def test_writer_thread_is_a_named_daemon_and_gone_after_close(
    tmp_path: Path,
) -> None:
    path = tmp_path / "hub.json"
    before = set(_settings_threads())
    store = SettingsStore(path)
    store.start_writer()
    store.start_writer()
    threads = [t for t in _settings_threads() if t not in before]
    assert len(threads) == 1
    assert threads[0].daemon is True
    store.close()
    store.close()
    assert not threads[0].is_alive()
    store.update("view_mode", lambda _old: "all")
    assert _saved(path)["view_mode"] == "all"
    store.start_writer()
    assert set(_settings_threads()) <= before


def test_without_writer_updates_are_synchronous(tmp_path: Path) -> None:
    path = tmp_path / "hub.json"
    store = SettingsStore(path)
    store.flush()
    before = set(_settings_threads())
    store.update("view_mode", lambda _old: "all")
    assert _saved(path)["view_mode"] == "all"
    assert set(_settings_threads()) <= before


def test_corrupt_file_is_copied_on_the_first_write(tmp_path: Path) -> None:
    path = tmp_path / "hub.json"
    path.write_text("{not json", encoding="utf-8")
    corrupt = SettingsStore(path)
    corrupt.start_writer()
    try:
        corrupt.update("view_mode", lambda _old: "all")
        corrupt.flush()
        copies = list(tmp_path.glob("hub.json.corrupt-*"))
        assert len(copies) == 1
        assert copies[0].read_text(encoding="utf-8") == "{not json"
        first_state = _saved(path)
        assert first_state["view_mode"] == "all"
        corrupt.update("view_mode", lambda _old: "active")
        corrupt.flush()
        assert _saved(tmp_path / "hub.json.bak") == first_state
        assert len(list(tmp_path.glob("hub.json.corrupt-*"))) == 1
    finally:
        corrupt.close()


def test_writer_error_is_logged_and_flush_returns(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    store: SettingsStore,
    tmp_path: Path,
) -> None:
    def broken_write(_path: Path, _text: str) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(settings_module, "_write_file", broken_write)
    with caplog.at_level(logging.ERROR, logger=settings_module.__name__):
        store.update("view_mode", lambda _old: "all")
        store.flush()
    assert store.get("view_mode") == "all"
    assert "boom" in caplog.text
    monkeypatch.undo()
    store.update("view_mode", lambda _old: "active")
    store.flush()
    assert _saved(tmp_path / "hub.json")["view_mode"] == "active"


def test_engine_stop_ends_the_writer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        user_config, "get_config_file_path", lambda: tmp_path / "config.toml"
    )
    path = tmp_path / "hub.json"
    before = set(_settings_threads())
    engine = build_engine(HubOptions(), lambda _s: None, settings_path=path)
    try:
        assert len(set(_settings_threads()) - before) == 1
        engine.settings.update("view_mode", lambda _old: "all")
    finally:
        engine.stop()
    assert set(_settings_threads()) <= before
    assert _saved(path)["view_mode"] == "all"
