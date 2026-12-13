"""Tests for hub.core.settings: defaults, saving, callback, corrupt and locked files."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import settings as settings_module
from mcp_coder.hub.core.settings import (
    DEFAULTS,
    SETTINGS_VERSION,
    SETTINGS_VERSION_KEY,
    Settings,
    SettingsStore,
    default_settings_path,
)


@pytest.fixture(name="hub_json")
def fixture_hub_json(tmp_path: Path) -> Path:
    """Path of a not yet existing hub.json."""
    return tmp_path / "hub.json"


def test_defaults_without_file(hub_json: Path) -> None:
    store = SettingsStore(hub_json)
    assert store.get("view_mode") == "active"
    assert store.get("filters.show_bot") is True
    assert store.get("launch.interactive") is False
    assert store.get("launch.bot") is False
    assert store.get("repos.mcp_coder.show") is True
    assert store.get("repos.mcp_coder.bot") is True
    assert store.get("repos.mcp_coder.interactive") is True
    assert store.get("unknown.key", "fallback") == "fallback"
    assert not hub_json.exists()


def test_view_extra_labels_default_is_empty() -> None:
    assert DEFAULTS["view"] == {"extra_labels": []}
    assert Settings({}).get("view.extra_labels") == []


def test_saved_returns_saved_values_only() -> None:
    settings = Settings({"repos": {"a": {"bot": True, "interactive": False}}})
    assert settings.saved("repos.a.bot") is True
    assert settings.saved("repos.a.interactive") is False
    assert settings.saved("repos.a.show") is None
    assert settings.saved("repos.b.bot") is None
    assert settings.saved("launch.bot") is None
    assert Settings({}).saved("log.level") is None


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


def test_theme_default_and_saved_value_wins() -> None:
    assert Settings({}).get("ui.theme") == "system"
    assert Settings({"ui": {"theme": "dark"}}).get("ui.theme") == "dark"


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
    assert store.get("view_mode") == "all"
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


def test_failed_backup_replace_still_writes_hub_json(
    hub_json: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    hub_json.write_text(json.dumps({"view_mode": "all"}), encoding="utf-8")
    real_replace = os.replace

    def replace_failing_for_backup(src: Any, dst: Any) -> None:
        if Path(dst).name == "hub.json.bak":
            raise OSError(5, "I/O error")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", replace_failing_for_backup)
    store = SettingsStore(hub_json)
    with caplog.at_level(logging.WARNING, logger=settings_module.__name__):
        store.update("view_mode", lambda _old: "active")

    assert json.loads(hub_json.read_text(encoding="utf-8")) == {"view_mode": "active"}
    assert not hub_json.with_name("hub.json.bak").exists()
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
    assert json.loads(hub_json.read_text(encoding="utf-8")) == {
        SETTINGS_VERSION_KEY: SETTINGS_VERSION,
        "view_mode": "all",
    }


_UNREADABLE = [b"", b"\x00" * 857, b"{not json", b"[1, 2]"]
_UNREADABLE_IDS = ["zero-byte", "all-nul", "invalid-json", "list"]


def _backup(hub_json: Path) -> Path:
    return hub_json.with_name("hub.json.bak")


@pytest.mark.parametrize("with_backup", [False, True], ids=["no-bak", "bak"])
def test_missing_file_has_no_load_problem(hub_json: Path, with_backup: bool) -> None:
    if with_backup:
        _backup(hub_json).write_text(
            json.dumps({"launch": {"bot": True}}), encoding="utf-8"
        )
    store = SettingsStore(hub_json)
    assert store.get("launch.bot") is False
    assert store.load_problem is None


@pytest.mark.parametrize("content", _UNREADABLE, ids=_UNREADABLE_IDS)
def test_unreadable_file_restored_from_backup(hub_json: Path, content: bytes) -> None:
    hub_json.write_bytes(content)
    backup = _backup(hub_json)
    backup.write_text(json.dumps({"launch": {"bot": True}}), encoding="utf-8")

    store = SettingsStore(hub_json)

    assert store.get("launch.bot") is True
    problem = store.load_problem
    assert problem is not None
    assert problem.kind == "restored"
    assert problem.file == hub_json
    assert problem.backup_time == (
        datetime.fromtimestamp(backup.stat().st_mtime).astimezone()
    )
    assert "restored from backup of" in problem.text()
    assert "hub.json.bak" in problem.details()


@pytest.mark.parametrize("content", _UNREADABLE, ids=_UNREADABLE_IDS)
@pytest.mark.parametrize(
    "backup_content", [None, b"\x00" * 857], ids=["no-bak", "nul-bak"]
)
def test_unreadable_file_without_good_backup_loads_defaults(
    hub_json: Path, content: bytes, backup_content: bytes | None
) -> None:
    hub_json.write_bytes(content)
    if backup_content is not None:
        _backup(hub_json).write_bytes(backup_content)

    store = SettingsStore(hub_json)

    assert store.get("launch.bot") is False
    assert store.get("view_mode") == "active"
    problem = store.load_problem
    assert problem is not None
    assert problem.kind == "defaults"
    assert problem.backup_time is None
    assert problem.text().endswith("Launch bot and Launch interactive are off")
    details = problem.details()
    assert str(hub_json) in details
    assert problem.error in details
    assert "hub.json.bak" in problem.error


def test_restored_without_backup_time_still_says_restored() -> None:
    problem = settings_module.SettingsLoadProblem(
        "restored", Path("hub.json"), "Expecting value", None
    )
    assert problem.text() == "Hub settings were unreadable — restored from backup"
    assert "defaults" not in problem.text()
    assert "Launch bot" not in problem.text()
    assert "Loaded from hub.json.bak" in problem.details()


def test_restored_settings_are_saved_on_next_write(hub_json: Path) -> None:
    hub_json.write_bytes(b"\x00" * 857)
    backup = _backup(hub_json)
    good = json.dumps({"launch": {"bot": True}}).encode("utf-8")
    backup.write_bytes(good)

    store = SettingsStore(hub_json)
    store.update("view_mode", lambda _old: "all")

    assert json.loads(hub_json.read_text(encoding="utf-8")) == {
        "launch": {"bot": True},
        "view_mode": "all",
    }
    assert len(_corrupt_copies(hub_json)) == 1
    assert backup.read_bytes() == good


def test_load_retries_once_on_permission_error(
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

    store = SettingsStore(hub_json)

    assert store.get("view_mode") == "all"
    assert store.load_problem is None


def test_log_load_problem(hub_json: Path, caplog: pytest.LogCaptureFixture) -> None:
    hub_json.write_bytes(b"")
    with caplog.at_level(logging.WARNING, logger=settings_module.__name__):
        store = SettingsStore(hub_json)
        assert not caplog.records

        store.log_load_problem()

        problem = store.load_problem
        assert problem is not None
        assert len(caplog.records) == 1
        assert caplog.records[0].levelno == logging.WARNING
        assert problem.text() in caplog.records[0].getMessage()
        assert problem.details() in caplog.records[0].getMessage()

        caplog.clear()
        SettingsStore(hub_json.with_name("other.json")).log_load_problem()
        assert not caplog.records


def test_default_settings_path_is_hub_json() -> None:
    assert default_settings_path().name == "hub.json"


# ---------------------------------------------------------------- migration


def _write(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_missing_file_has_marker_and_no_migration(hub_json: Path) -> None:
    store = SettingsStore(hub_json)
    assert store.get(SETTINGS_VERSION_KEY) == SETTINGS_VERSION
    assert store.load_problem is None
    assert store.migrate_launch_defaults(["a"]) == ()
    assert store.get("repos.a.bot") is True
    assert not hub_json.exists()


def test_corrupt_file_has_marker_problem_and_no_migration(hub_json: Path) -> None:
    hub_json.write_bytes(b"\x00" * 10)
    store = SettingsStore(hub_json)
    assert store.get(SETTINGS_VERSION_KEY) == SETTINGS_VERSION
    assert store.load_problem is not None
    assert store.load_problem.kind == "defaults"
    assert store.migrate_launch_defaults(["a"]) == ()


def test_non_object_file_sets_load_problem(hub_json: Path) -> None:
    _write(hub_json, [1, 2])
    store = SettingsStore(hub_json)
    assert store.load_problem is not None
    assert str(hub_json) in store.load_problem.details()


def test_backup_restore_without_marker_is_migrated(hub_json: Path) -> None:
    hub_json.write_bytes(b"\x00" * 10)
    _write(hub_json.with_name("hub.json.bak"), {"repos": {"a": {"bot": True}}})
    store = SettingsStore(hub_json)
    assert store.load_problem is not None
    assert store.load_problem.kind == "restored"

    assert store.migrate_launch_defaults(["a", "b"]) == ("a", "b")

    saved = _read(hub_json)
    assert saved[SETTINGS_VERSION_KEY] == SETTINGS_VERSION
    assert saved["repos"] == {
        "a": {"bot": True, "interactive": False},
        "b": {"bot": False, "interactive": False},
    }


def test_backup_restore_with_marker_is_not_migrated(hub_json: Path) -> None:
    hub_json.write_bytes(b"\x00" * 10)
    _write(
        hub_json.with_name("hub.json.bak"),
        {SETTINGS_VERSION_KEY: SETTINGS_VERSION, "view_mode": "all"},
    )
    store = SettingsStore(hub_json)
    assert store.migrate_launch_defaults(["a"]) == ()
    assert hub_json.read_bytes() == b"\x00" * 10


def test_file_without_marker_is_migrated_once(hub_json: Path) -> None:
    _write(
        hub_json,
        {
            "view_mode": "all",
            "repos": {"a": {"bot": True}, "b": {"show": False}, "c": "junk"},
        },
    )
    store = SettingsStore(hub_json)
    assert store.load_problem is None

    assert store.migrate_launch_defaults(["a", "b", "c", "d"]) == ("a", "b", "c", "d")

    saved = _read(hub_json)
    assert saved[SETTINGS_VERSION_KEY] == SETTINGS_VERSION
    assert saved["view_mode"] == "all"
    assert saved["repos"] == {
        "a": {"bot": True, "interactive": False},
        "b": {"show": False, "bot": False, "interactive": False},
        "c": {"bot": False, "interactive": False},
        "d": {"bot": False, "interactive": False},
    }
    assert store.get("repos.a.bot") is True
    assert store.get("repos.d.interactive") is False
    assert store.migrate_launch_defaults(["e"]) == ()
    assert SettingsStore(hub_json).migrate_launch_defaults(["e"]) == ()
    assert "e" not in _read(hub_json)["repos"]


def test_migration_skips_repos_with_both_values(hub_json: Path) -> None:
    _write(hub_json, {"repos": {"a": {"bot": True, "interactive": True}}})
    store = SettingsStore(hub_json)
    assert store.migrate_launch_defaults(["a"]) == ()
    saved = _read(hub_json)
    assert saved[SETTINGS_VERSION_KEY] == SETTINGS_VERSION
    assert saved["repos"] == {"a": {"bot": True, "interactive": True}}


def test_file_with_marker_is_not_migrated(hub_json: Path) -> None:
    _write(hub_json, {SETTINGS_VERSION_KEY: SETTINGS_VERSION, "view_mode": "all"})
    store = SettingsStore(hub_json)
    assert store.migrate_launch_defaults(["a"]) == ()
    assert _read(hub_json) == {
        SETTINGS_VERSION_KEY: SETTINGS_VERSION,
        "view_mode": "all",
    }


def test_migration_with_writer_is_on_disk_after_flush(hub_json: Path) -> None:
    _write(hub_json, {"view_mode": "all"})
    store = SettingsStore(hub_json)
    store.start_writer()
    try:
        assert store.migrate_launch_defaults(["a"]) == ("a",)
        store.flush()
        saved = _read(hub_json)
        assert saved[SETTINGS_VERSION_KEY] == SETTINGS_VERSION
        assert saved["repos"] == {"a": {"bot": False, "interactive": False}}
    finally:
        store.close()
