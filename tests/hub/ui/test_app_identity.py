"""Tests for ``register_windows_identity``: AppUserModelID and registry name."""

from __future__ import annotations

import importlib
import logging
import sys
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.hub.ui.app_identity import (
    APP_NAME,
    APP_USER_MODEL_ID,
    REGISTRY_KEY,
    register_windows_identity,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

_MODULE = "mcp_coder.hub.ui.app_identity"


class _FakeKey:
    """Context manager standing in for the key ``CreateKeyEx`` returns."""

    def __enter__(self) -> _FakeKey:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


def _patch_registry(
    monkeypatch: pytest.MonkeyPatch, create_key: Any, hresult: int = 0
) -> tuple[MagicMock, list[tuple[Any, ...]]]:
    """Patch ``ctypes.windll`` and ``SetValueEx``; return the windll and values.

    The AppUserModelID call returns ``hresult`` (0 = success).
    """
    fake_windll = MagicMock()
    set_id = fake_windll.shell32.SetCurrentProcessExplicitAppUserModelID
    set_id.return_value = hresult
    monkeypatch.setattr("ctypes.windll", fake_windll, raising=False)
    monkeypatch.setattr(f"{_MODULE}.winreg.CreateKeyEx", create_key, raising=False)
    values: list[tuple[Any, ...]] = []

    def set_value(key: Any, name: str, reserved: int, kind: int, value: str) -> None:
        values.append((key, name, reserved, kind, value))

    monkeypatch.setattr(f"{_MODULE}.winreg.SetValueEx", set_value, raising=False)
    return fake_windll, values


def test_registers_app_user_model_id_and_display_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    winreg = importlib.import_module("winreg")
    key = _FakeKey()
    opened: list[tuple[Any, str]] = []

    def create_key(root: Any, path: str) -> _FakeKey:
        opened.append((root, path))
        return key

    fake_windll, values = _patch_registry(monkeypatch, create_key)

    register_windows_identity()

    set_id = fake_windll.shell32.SetCurrentProcessExplicitAppUserModelID
    set_id.assert_called_once_with(APP_USER_MODEL_ID)
    assert opened == [(winreg.HKEY_CURRENT_USER, REGISTRY_KEY)]
    assert values == [(key, "DisplayName", 0, winreg.REG_SZ, "mcp-coder hub")]
    assert APP_NAME == "mcp-coder hub"
    assert REGISTRY_KEY == r"Software\Classes\AppUserModelId\mcp-coder.hub"


def test_registry_failure_logs_one_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def create_key(_root: Any, _path: str) -> _FakeKey:
        raise OSError("access denied")

    _fake_windll, values = _patch_registry(monkeypatch, create_key)

    register_windows_identity()

    assert values == []
    warnings = [
        record
        for record in caplog.records
        if record.name == _MODULE and record.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert "access denied" in warnings[0].getMessage()


def test_failing_app_user_model_id_logs_one_warning_and_still_registers(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def create_key(_root: Any, _path: str) -> _FakeKey:
        return _FakeKey()

    # E_INVALIDARG as ctypes returns it: a negative signed 32-bit int.
    _fake_windll, values = _patch_registry(monkeypatch, create_key, -2147024809)

    register_windows_identity()

    warnings = [
        record
        for record in caplog.records
        if record.name == _MODULE and record.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert "0x80070057" in warnings[0].getMessage()
    assert [value[1] for value in values] == ["DisplayName"]
