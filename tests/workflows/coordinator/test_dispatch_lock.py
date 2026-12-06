"""Tests for the coordinator dispatch lock."""

import json
import os
from pathlib import Path

import pytest

from mcp_coder.mcp_workspace import file_lock
from mcp_coder.workflows.coordinator import dispatch_lock as dispatch_lock_module
from mcp_coder.workflows.coordinator.dispatch_lock import (
    DispatchLockError,
    LockHolder,
    dispatch_lock,
    dispatch_lock_path,
    read_lock_holder,
)


def test_dispatch_lock_path_is_under_user_app_data(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        dispatch_lock_module,
        "get_user_app_data_dir",
        lambda app_name: tmp_path / f".{app_name}",
    )

    path = dispatch_lock_path()

    assert path == tmp_path / ".mcp_coder" / "coordinator_dispatch.lock"
    assert path.as_posix().endswith(".mcp_coder/coordinator_dispatch.lock")


def test_acquire_writes_holder_and_clears_it_on_release(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"

    with dispatch_lock(path, "coordinator") as state:
        assert state.acquired is True
        assert state.holder is None
        holder = read_lock_holder(path)
        assert holder is not None
        assert holder.owner == "coordinator"
        assert holder.pid == os.getpid()
        assert isinstance(holder.started, str)
        assert holder.started

    assert path.read_bytes() == b""
    assert read_lock_holder(path) is None


def test_acquire_replaces_longer_leftover(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"
    path.write_bytes(b"x" * 500 + b"\nmore garbage\n")

    with dispatch_lock(path, "hub"):
        content = path.read_bytes().decode("utf-8")
        lines = content.splitlines()
        assert len(lines) == 1
        assert content.endswith("\n")
        data = json.loads(lines[0])
        assert data["owner"] == "hub"
        assert data["pid"] == os.getpid()


def test_nested_cycle_skips_and_reports_holder(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"

    with dispatch_lock(path, "hub") as outer:
        assert outer.acquired is True
        with dispatch_lock(path, "coordinator") as inner:
            assert inner.acquired is False
            assert inner.holder is not None
            assert inner.holder.owner == "hub"
            assert inner.holder.pid == os.getpid()
        # The skipper does not clear the holder line.
        holder = read_lock_holder(path)
        assert holder is not None
        assert holder.owner == "hub"


def test_skip_with_unknown_holder(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"

    with file_lock(path, 0):
        with dispatch_lock(path, "coordinator") as state:
            assert state.acquired is False
            assert state.holder is None


def test_unopenable_lock_file_raises_dispatch_lock_error(tmp_path: Path) -> None:
    regular_file = tmp_path / "not_a_dir"
    regular_file.write_text("x", encoding="utf-8")
    path = regular_file / "x.lock"

    with pytest.raises(DispatchLockError):
        with dispatch_lock(path, "coordinator"):
            pass


def test_body_oserror_propagates_unchanged_and_releases(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"
    raised = ConnectionError("network down")

    with pytest.raises(ConnectionError) as exc_info:
        with dispatch_lock(path, "coordinator"):
            raise raised

    assert exc_info.value is raised
    assert not isinstance(exc_info.value, DispatchLockError)
    with dispatch_lock(path, "coordinator") as state:
        assert state.acquired is True


def test_read_lock_holder_missing_file(tmp_path: Path) -> None:
    assert read_lock_holder(tmp_path / "missing.lock") is None


def test_read_lock_holder_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"
    path.write_bytes(b"")
    assert read_lock_holder(path) is None


def test_read_lock_holder_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"
    path.write_bytes(b"{not json\n")
    assert read_lock_holder(path) is None


def test_read_lock_holder_missing_key(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"
    path.write_bytes(b'{"owner": "hub", "pid": 1}\n')
    assert read_lock_holder(path) is None


def test_read_lock_holder_valid_line(tmp_path: Path) -> None:
    path = tmp_path / "dispatch.lock"
    path.write_bytes(
        b'{"owner": "hub", "pid": 42, "started": "2026-12-06T10:00:00+01:00"}\n'
    )
    assert read_lock_holder(path) == LockHolder("hub", 42, "2026-12-06T10:00:00+01:00")
