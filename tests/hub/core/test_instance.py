"""Tests for hub.core.instance: the single-instance lock taken by ``build_engine``."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

import pytest

from mcp_coder.hub.core import instance, log_handlers
from mcp_coder.hub.core.app import build_engine
from mcp_coder.hub.core.engine import HubEngine, empty_registry
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace import FileLockTimeout
from tests.hub.conftest import SnapshotRecorder


def _build(tmp_path: Path, *, single_instance: bool) -> HubEngine:
    return build_engine(
        HubOptions(),
        SnapshotRecorder(),
        settings_path=tmp_path / "hub.json",
        registry_provider=empty_registry,
        single_instance=single_instance,
        lock_path=tmp_path / "hub.lock",
    )


def test_second_single_instance_build_raises(tmp_path: Path) -> None:
    first = _build(tmp_path, single_instance=True)
    try:
        with pytest.raises(FileLockTimeout):
            _build(tmp_path, single_instance=True)
    finally:
        first.stop()


def test_second_attempt_builds_no_log_handlers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _build(tmp_path, single_instance=True)
    try:
        second_log = tmp_path / "second" / "logs" / "hub.log"
        monkeypatch.setattr(log_handlers, "hub_log_path", lambda: second_log)
        original = log_handlers.build_log_handlers
        calls: list[object] = []

        def spy(
            specs: Sequence[log_handlers.LogHandlerSpec], settings: Settings
        ) -> dict[str, logging.Handler]:
            calls.append(specs)
            return original(specs, settings)

        monkeypatch.setattr(log_handlers, "build_log_handlers", spy)
        with pytest.raises(FileLockTimeout):
            _build(tmp_path, single_instance=True)
        assert not calls
        assert not second_log.parent.exists()
    finally:
        first.stop()


def test_stop_releases_the_lock(tmp_path: Path) -> None:
    first = _build(tmp_path, single_instance=True)
    first.stop()
    third = _build(tmp_path, single_instance=True)
    third.stop()


def test_without_single_instance_both_build(tmp_path: Path) -> None:
    first = _build(tmp_path, single_instance=False)
    try:
        second = _build(tmp_path, single_instance=False)
        second.stop()
    finally:
        first.stop()


def test_failed_build_releases_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(
        specs: Sequence[log_handlers.LogHandlerSpec], settings: Settings
    ) -> dict[str, logging.Handler]:
        del specs, settings
        raise RuntimeError("handler build failed")

    with monkeypatch.context() as patch:
        patch.setattr(log_handlers, "build_log_handlers", broken)
        with pytest.raises(RuntimeError, match="handler build failed"):
            _build(tmp_path, single_instance=True)
    engine = _build(tmp_path, single_instance=True)
    engine.stop()


def test_default_lock_path_under_user_app_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    names: list[str] = []

    def fake_app_data(name: str) -> Path:
        names.append(name)
        return tmp_path / "appdata"

    monkeypatch.setattr(instance, "get_user_app_data_dir", fake_app_data)
    assert instance.default_lock_path() == tmp_path / "appdata" / "hub.lock"
    assert names == ["mcp_coder"]
