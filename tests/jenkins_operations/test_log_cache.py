"""Tests for the console-log cache of finished Jenkins builds."""

import os
import time
from pathlib import Path

import pytest

from mcp_coder.jenkins_operations import log_cache
from mcp_coder.jenkins_operations.log_cache import LogCache, open_log_cache


class _Fetch:
    """Fetch double that records its calls and returns a fixed text."""

    def __init__(self, text: str = "log text\n") -> None:
        self.text = text
        self.calls: list[tuple[str, int]] = []

    def __call__(self, job_path: str, number: int) -> str:
        self.calls.append((job_path, number))
        return self.text


def _age(path: Path, days: float) -> None:
    """Set the access and modification time of ``path`` to ``days`` ago."""
    stamp = time.time() - days * 86400
    os.utime(path, (stamp, stamp))


def test_finished_build_is_fetched_once(tmp_path: Path) -> None:
    cache = LogCache(tmp_path / "logs")
    fetch = _Fetch()

    first = cache.get("Folder/Job", 7, True, fetch)
    second = cache.get("Folder/Job", 7, True, fetch)

    assert fetch.calls == [("Folder/Job", 7)]
    assert first == second == fetch.text


def test_running_build_is_never_cached(tmp_path: Path) -> None:
    root = tmp_path / "logs"
    cache = LogCache(root)
    fetch = _Fetch()

    cache.get("Job", 1, False, fetch)
    cache.get("Job", 1, False, fetch)

    assert len(fetch.calls) == 2
    assert not root.exists() or not any(root.iterdir())


def test_cached_text_is_byte_exact(tmp_path: Path) -> None:
    cache = LogCache(tmp_path / "logs")
    text = "line one\r\nprogress\rdone → ok\n"
    fetch = _Fetch(text)

    cache.get("Job", 3, True, fetch)
    again = cache.get("Job", 3, True, fetch)

    assert again == text
    assert len(fetch.calls) == 1
    assert cache.path("Job", 3).read_bytes() == text.encode("utf-8")


def test_path_keys_do_not_collide(tmp_path: Path) -> None:
    cache = LogCache(tmp_path / "logs")

    assert cache.path("A/B", 1) != cache.path("A_B", 1)
    assert cache.path("A", 12) != cache.path("A_1", 2)
    name = cache.path("A/B\\C", 1).name
    assert "/" not in name
    assert "\\" not in name
    assert cache.path("A/B", 1).parent == tmp_path / "logs"


def test_open_deletes_old_files_only(tmp_path: Path) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    old = root / "old_1.txt"
    recent = root / "recent_1.txt"
    old.write_text("old", encoding="utf-8")
    recent.write_text("recent", encoding="utf-8")
    _age(old, 15)
    _age(recent, 1)

    LogCache(root)

    assert not old.exists()
    assert recent.exists()


def test_open_with_missing_root_does_not_raise(tmp_path: Path) -> None:
    root = tmp_path / "missing"

    cache = LogCache(root)

    assert cache.root == root
    assert not root.exists()


def test_open_skips_files_that_cannot_be_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    old = root / "old_1.txt"
    old.write_text("old", encoding="utf-8")
    _age(old, 15)

    def _locked(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError(f"locked: {self}")

    monkeypatch.setattr(Path, "unlink", _locked)

    LogCache(root)

    assert old.exists()


def test_replace_race_returns_text_and_leaves_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "logs"
    cache = LogCache(root)
    fetch = _Fetch()

    def _denied(src: object, dst: object) -> None:
        raise PermissionError(f"in use: {dst}")

    monkeypatch.setattr("mcp_coder.jenkins_operations.log_cache.os.replace", _denied)

    assert cache.get("Job", 5, True, fetch) == fetch.text
    assert not list(root.glob("*.tmp"))


def test_deleted_cache_file_is_fetched_again(tmp_path: Path) -> None:
    cache = LogCache(tmp_path / "logs")
    fetch = _Fetch()

    cache.get("Job", 9, True, fetch)
    cache.path("Job", 9).unlink()
    cache.get("Job", 9, True, fetch)

    assert len(fetch.calls) == 2


def test_failed_write_still_returns_text(tmp_path: Path) -> None:
    root = tmp_path / "f"
    root.write_text("not a folder", encoding="utf-8")
    cache = LogCache(root)
    fetch = _Fetch()

    assert cache.get("Job", 2, True, fetch) == fetch.text
    assert root.read_text(encoding="utf-8") == "not a folder"


def test_open_log_cache_uses_user_app_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def _fake_dir(app_name: str) -> Path:
        calls.append(app_name)
        return tmp_path

    monkeypatch.setattr(log_cache, "get_user_app_data_dir", _fake_dir)

    cache = open_log_cache()

    assert cache.root == tmp_path / "jenkins_logs"
    assert calls == ["mcp_coder"]
