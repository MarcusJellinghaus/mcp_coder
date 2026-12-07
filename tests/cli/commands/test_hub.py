"""Tests for the ``mcp-coder hub`` command (Qt-free: ``run_hub`` is faked)."""

from __future__ import annotations

import argparse
import sys
import types

import pytest

from mcp_coder.cli.commands.hub import execute_hub
from mcp_coder.cli.main import create_parser
from mcp_coder.hub.core.options import HubOptions


def _install_fake_app(
    monkeypatch: pytest.MonkeyPatch,
    run_hub: object,
) -> None:
    fake_module = types.ModuleType("mcp_coder.hub.ui.app")
    fake_module.__dict__["run_hub"] = run_hub
    monkeypatch.setitem(sys.modules, "mcp_coder.hub.ui.app", fake_module)


def _raise_import_error(name: str) -> object:
    def run_hub(options: HubOptions) -> int:
        raise ModuleNotFoundError(f"No module named {name!r}", name=name)

    return run_hub


@pytest.mark.parametrize(
    ("no_launch", "minimized", "expected"),
    [
        (True, False, HubOptions(no_launch=True)),
        (False, False, HubOptions()),
        (False, True, HubOptions(minimized=True)),
        (True, True, HubOptions(no_launch=True, minimized=True)),
    ],
)
def test_execute_hub_passes_options_and_return_value(
    monkeypatch: pytest.MonkeyPatch,
    no_launch: bool,
    minimized: bool,
    expected: HubOptions,
) -> None:
    received: list[HubOptions] = []

    def run_hub(options: HubOptions) -> int:
        received.append(options)
        return 7

    _install_fake_app(monkeypatch, run_hub)

    result = execute_hub(argparse.Namespace(no_launch=no_launch, minimized=minimized))

    assert result == 7
    assert received == [expected]


@pytest.mark.parametrize("name", ["PySide6", "shiboken6"])
def test_execute_hub_missing_qt_prints_install_hint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    _install_fake_app(monkeypatch, _raise_import_error(name))

    result = execute_hub(argparse.Namespace(no_launch=False, minimized=False))

    assert result == 1
    assert 'Install with: pip install "mcp-coder[hub]"' in capsys.readouterr().err


@pytest.mark.parametrize("name", ["PySide6.QtSvg", "other"])
def test_execute_hub_other_import_error_propagates(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    _install_fake_app(monkeypatch, _raise_import_error(name))

    with pytest.raises(ImportError) as exc_info:
        execute_hub(argparse.Namespace(no_launch=False, minimized=False))

    assert exc_info.value.name == name


def test_hub_parser_no_launch() -> None:
    args = create_parser().parse_args(["hub", "--no-launch"])

    assert args.command == "hub"
    assert args.no_launch is True


def test_hub_parser_default() -> None:
    args = create_parser().parse_args(["hub"])

    assert args.command == "hub"
    assert args.no_launch is False
    assert args.minimized is False


def test_hub_parser_minimized() -> None:
    args = create_parser().parse_args(["hub", "--minimized"])

    assert args.command == "hub"
    assert args.minimized is True
