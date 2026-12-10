"""Tests for hub.core.settings: defaults, saving, callback, corrupt and locked files."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import settings as settings_module
from mcp_coder.hub.core.settings import Settings, SettingsStore, default_settings_path


@pytest.fixture(name="hub_json")
def fixture_hub_json(tmp_path: Path) -> Path:
    """Path of a not yet existing hub.json."""
    return tmp_path / "hub.json"


def test_defaults_without_file(hub_json: Path) -> None:
    store = SettingsStore(hub_json)
    assert store.get("view_mode") == "active"
    assert store.get("filters.show_bot") is True
    assert store.get("launch.interactive") is False
    assert store.get("repos.mcp_coder.show") is True
    assert store.get("repos.mcp_coder.bot") is False
    assert store.get("unknown.key", "fallback") == "fallback"
    assert not hub_json.exists()


def test_saved_values_win(hub_json: Path) -> None:
    hub_json.write_text(
        json.dumps(
            {"filters": {"show_bot": False}, "repos": {"mcp_coder": {"show": False}}}
        ),
        encoding="utf-8",
    )
    store = SettingsStore(hub_json)
    assert store.get("filters.show_bot") is False
    assert store.get("filters.show_human") is True
    assert store.get("repos.mcp_coder.show") is False
    assert store.get("repos.other.show") is True


def test_log_level_default_and_saved_value_wins() -> None:
    assert Settings({}).get("log.level") == "INFO"
    assert Settings({"log": {"level": "ERROR"}}).get("log.level") == "ERROR"


def test_unknown_top_level_keys_survive_save(hub_json: Path) -> None:
    hub_json.write_text(json.dumps({"table": {"widths": [1, 2]}}), encoding="utf-8")
    store = SettingsStore(hub_json)
    store.update("view_mode", lambda _old: "all")
    saved = json.loads(hub_json.read_text(encoding="utf-8"))
    assert saved == {"table": {"widths": [1, 2]}, "view_mode": "all"}


def test_update_calls_callback(hub_json: Path) -> None:
    calls: list[tuple[str, Any, Any]] = []
    store = SettingsStore(hub_json)
    store.set_on_change(lambda path, old, new: calls.append((path, old, new)))
    store.update("repos.mcp_coder.show", lambda old: not old)
    assert calls == [("repos.mcp_coder.show", True, False)]
    assert store.get("repos.mcp_coder.show") is False


def test_update_without_notify_skips_callback(hub_json: Path) -> None:
    calls: list[tuple[str, Any, Any]] = []
    store = SettingsStore(hub_json)
    store.set_on_change(lambda path, old, new: calls.append((path, old, new)))
    store.update("view_mode", lambda _old: "all", notify=False)
    assert not calls
    assert store.get("view_mode") == "all"


def test_snapshot_unaffected_by_later_update(hub_json: Path) -> None:
    store = SettingsStore(hub_json)
    store.update("filters.show_bot", lambda _old: True)
    snapshot = store.snapshot()
    store.update("filters.show_bot", lambda _old: False)
    assert snapshot.get("filters.show_bot") is True
    assert store.get("filters.show_bot") is False


def test_settings_snapshot_is_read_only() -> None:
    snapshot = Settings({"filters": {"show_bot": False}})
    with pytest.raises(TypeError):
        snapshot.data["filters"]["show_bot"] = True
    assert snapshot.get("filters.show_bot") is False


def _corrupt_copies(hub_json: Path) -> list[Path]:
    return sorted(hub_json.parent.glob("hub.json.corrupt-*"))


def test_durable_write_fsyncs_before_replace(
    hub_json: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub_json.write_text(json.dumps({"view_mode": "all"}), encoding="utf-8")
    real_fsync = os.fsync
    real_replace = os.replace
    calls: list[tuple[str, str]] = []

    def recording_fsync(fd: int) -> None:
        calls.append(("fsync", ""))
        real_fsync(fd)

    def recording_replace(src: Any, dst: Any) -> None:
        calls.append(("replace", Path(dst).name))
        real_replace(src, dst)

    monkeypatch.setattr(os, "fsync", recording_fsync)
    monkeypatch.setattr(os, "replace", recording_replace)
    store = SettingsStore(hub_json)
    store.update("view_mode", lambda _old: "active")

    assert calls == [
        ("fsync", ""),
        ("replace", "hub.json.bak"),
        ("fsync", ""),
        ("replace", "hub.json"),
    ]


def test_readable_file_becomes_backup_on_write(hub_json: Path) -> None:
    hub_json.write_text(json.dumps({"view_mode": "all"}), encoding="utf-8")
    store = SettingsStore(hub_json)
    store.update("view_mode", lambda _old: "active")

    backup = hub_json.with_name("hub.json.bak")
    assert json.loads(backup.read_text(encoding="utf-8")) == {"view_mode": "all"}
    assert json.loads(hub_json.read_text(encoding="utf-8")) == {"view_mode": "active"}


def test_corrupt_file_is_copied_and_good_backup_kept(hub_json: Path) -> None:
    corrupt = b"{not json"
    hub_json.write_bytes(corrupt)
    backup = hub_json.with_name("hub.json.bak")
    good = json.dumps({"view_mode": "all"}).encode("utf-8")
    backup.write_bytes(good)
    store = SettingsStore(hub_json)
    assert store.get("view_mode") == "active"
    assert hub_json.exists()
    assert hub_json.read_bytes() == corrupt

    store.update("view_mode", lambda _old: "all")

    copies = _corrupt_copies(hub_json)
    assert len(copies) == 1
    assert copies[0].read_bytes() == corrupt
    assert hub_json.exists()
    assert backup.read_bytes() == good
    assert json.loads(hub_json.read_text(encoding="utf-8")) == {"view_mode": "all"}


def test_non_object_file_counts_as_corrupt(hub_json: Path) -> None:
    hub_json.write_text("[1, 2]", encoding="utf-8")
    store = SettingsStore(hub_json)
    assert store.get("filters.show_bot") is True
    store.update("view_mode", lambda _old: "all")

    copies = _corrupt_copies(hub_json)
    assert len(copies) == 1
    assert copies[0].read_text(encoding="utf-8") == "[1, 2]"
    assert not hub_json.with_name("hub.json.bak").exists()


@pytest.mark.parametrize(
    ("content", "expected_data", "has_error"),
    [
        (None, None, False),
        (b"", None, True),
        (b"\x00" * 857, None, True),
        (b"[1, 2]", None, True),
        (b"{not json", None, True),
        (b'{"view_mode": "all"}', {"view_mode": "all"}, False),
    ],
    ids=["missing", "zero-byte", "all-nul", "list", "invalid-json", "object"],
)
def test_read_object(
    hub_json: Path,
    content: bytes | None,
    expected_data: dict[str, Any] | None,
    has_error: bool,
) -> None:
    if content is not None:
        hub_json.write_bytes(content)
    data, error = settings_module._read_object(hub_json)
    assert data == expected_data
    assert (error is not None) is has_error


def test_read_object_retries_once_on_permission_error(
    hub_json: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub_json.write_text(json.dumps({"view_mode": "all"}), encoding="utf-8")
    real_read_text = Path.read_text
    failures = {"left": 1}

    def flaky_read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        if failures["left"] > 0:
            failures["left"] -= 1
            raise PermissionError("locked")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", flaky_read_text)
    monkeypatch.setattr(settings_module, "_REPLACE_RETRY_DELAY", 0)

    assert settings_module._read_object(hub_json) == ({"view_mode": "all"}, None)

    failures["left"] = 2
    data, error = settings_module._read_object(hub_json)
    assert data is None
    assert error is not None and "locked" in error


def test_replace_fails_twice_with_existing_file_keeps_memory(
    hub_json: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    original = json.dumps({"view_mode": "all"})
    hub_json.write_text(original, encoding="utf-8")

    def failing_replace(_src: Any, _dst: Any) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(os, "replace", failing_replace)
    monkeypatch.setattr(settings_module, "_REPLACE_RETRY_DELAY", 0)
    store = SettingsStore(hub_json)
    with caplog.at_level(logging.WARNING, logger=settings_module.__name__):
        store.update("view_mode", lambda _old: "active")

    assert store.get("view_mode") == "active"
    assert hub_json.read_text(encoding="utf-8") == original
    assert "Could not save hub settings" in caplog.text
    assert not list(hub_json.parent.glob("*.tmp"))


def test_replace_fails_twice_keeps_memory(
    hub_json: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def failing_replace(_src: Any, _dst: Any) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(os, "replace", failing_replace)
    monkeypatch.setattr(settings_module, "_REPLACE_RETRY_DELAY", 0)
    store = SettingsStore(hub_json)
    with caplog.at_level(logging.WARNING, logger=settings_module.__name__):
        store.update("view_mode", lambda _old: "all")

    assert store.get("view_mode") == "all"
    assert not hub_json.exists()
    assert "Could not save hub settings" in caplog.text
    assert not list(hub_json.parent.glob("*.tmp"))


def test_replace_fails_once_then_saves(
    hub_json: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_replace = os.replace
    attempts: list[int] = []

    def flaky_replace(src: Any, dst: Any) -> None:
        attempts.append(1)
        if len(attempts) == 1:
            raise PermissionError("locked")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky_replace)
    monkeypatch.setattr(settings_module, "_REPLACE_RETRY_DELAY", 0)
    store = SettingsStore(hub_json)
    store.update("view_mode", lambda _old: "all")

    assert len(attempts) == 2
    assert json.loads(hub_json.read_text(encoding="utf-8")) == {"view_mode": "all"}


def test_default_settings_path_is_hub_json() -> None:
    assert default_settings_path().name == "hub.json"
