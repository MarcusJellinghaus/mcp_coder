"""Tests for the Qt-free About text builder."""

from __future__ import annotations

import importlib.metadata
import json
import platform
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest

import mcp_coder
from mcp_coder.hub.core.about import AboutInfo, build_about, version_commit

_EDITABLE = json.dumps({"url": "file:///x", "dir_info": {"editable": True}})
_SHA40 = "0123456789abcdef0123456789abcdef01234567"


class _FakeDist:
    """Distribution stand-in returning a fixed ``direct_url.json`` or ``None``."""

    def __init__(self, direct_url: str | None) -> None:
        self._direct_url = direct_url

    def read_text(self, filename: str) -> str | None:
        """Return the stored text for ``direct_url.json``, else ``None``."""
        if filename == "direct_url.json":
            return self._direct_url
        return None


def _dists(*texts: str | None) -> Callable[[], Iterable[_FakeDist]]:
    return lambda: [_FakeDist(text) for text in texts]


def _versions(
    values: dict[str, str], missing: tuple[str, ...] = ()
) -> Callable[[str], str]:
    def lookup(name: str) -> str:
        if name in missing:
            raise importlib.metadata.PackageNotFoundError(name)
        return values.get(name, "1.0")

    return lookup


def _build(
    *,
    version: Callable[[str], str] | None = None,
    distributions: Callable[[], Iterable[_FakeDist]] | None = None,
    environ: dict[str, str] | None = None,
    head_sha: Callable[[Path], str | None] | None = None,
    pyside_version: str = "6.8.1",
    qt_version: str = "6.8.2",
) -> AboutInfo:
    return build_about(
        pyside_version,
        qt_version,
        version=version or _versions({"mcp-coder": "0.1.20"}),
        distributions=distributions or _dists(),
        environ=environ if environ is not None else {},
        head_sha=head_sha or (lambda _path: "a" * 40),
    )


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.1.21.dev333+gdd429ee39", "dd429ee39"),
        ("0.1.21.dev333+gdd429ee39.d20261210", "dd429ee39"),
        ("0.1.20", None),
    ],
)
def test_version_commit(version: str, expected: str | None) -> None:
    assert version_commit(version) == expected


def test_version_line_shows_commit_for_dev_version() -> None:
    info = _build(version=_versions({"mcp-coder": "0.1.21.dev333+gdd429ee39"}))
    assert "  mcp-coder: 0.1.21.dev333+gdd429ee39 (commit dd429ee39)\n" in info.text


def test_version_line_without_commit_for_tagged_release() -> None:
    info = _build(version=_versions({"mcp-coder": "0.1.20"}))
    assert "  mcp-coder: 0.1.20\n" in info.text
    assert "(commit" not in info.text


def test_editable_install_shows_head() -> None:
    calls: list[Path] = []

    def head_sha(path: Path) -> str | None:
        calls.append(path)
        return "a" * 40

    info = _build(distributions=_dists(None, _EDITABLE), head_sha=head_sha)

    assert "editable → " in info.text
    assert "(HEAD aaaaaaaaa)" in info.text
    assert calls == [Path(mcp_coder.__file__).resolve().parent.parent.parent]


def test_editable_head_none_renders_unknown() -> None:
    info = _build(distributions=_dists(_EDITABLE), head_sha=lambda _path: None)
    assert "(HEAD unknown)" in info.text


def test_editable_head_raising_renders_unknown() -> None:
    def head_sha(_path: Path) -> str | None:
        raise OSError("boom")

    info = _build(distributions=_dists(_EDITABLE), head_sha=head_sha)
    assert "(HEAD unknown)" in info.text


def test_git_install_uses_vcs_commit_id() -> None:
    direct_url = json.dumps(
        {"url": "https://x", "vcs_info": {"vcs": "git", "commit_id": _SHA40}}
    )
    info = _build(distributions=_dists(direct_url))
    assert f"installed (git {_SHA40[:9]}) → " in info.text


def test_git_install_without_commit_id_falls_back_to_version() -> None:
    direct_url = json.dumps({"url": "https://x", "vcs_info": {"vcs": "git"}})
    info = _build(
        version=_versions({"mcp-coder": "0.1.21.dev333+gdd429ee39"}),
        distributions=_dists(direct_url),
    )
    assert "installed (git dd429ee39) → " in info.text


@pytest.mark.parametrize("texts", [(None,), ()])
def test_pypi_install(texts: tuple[str | None, ...]) -> None:
    info = _build(distributions=_dists(*texts))
    assert "  mcp-coder: installed → " in info.text


def test_unparseable_direct_url_renders_unknown() -> None:
    info = _build(distributions=_dists("{not json"))
    assert "  mcp-coder: unknown → " in info.text


def test_missing_workspace_package_renders_unknown() -> None:
    info = _build(
        version=_versions({"mcp-coder": "0.1.20"}, missing=("mcp-workspace",))
    )
    assert "  mcp-workspace: unknown\n" in info.text


def test_missing_mcp_coder_package_renders_unknown() -> None:
    info = _build(version=_versions({}, missing=("mcp-coder",)))
    assert info.log_lines[0].startswith("mcp-coder hub unknown (")


def test_environment_variables() -> None:
    info = _build(environ={"VIRTUAL_ENV": "C:/v"})
    assert "  VIRTUAL_ENV: C:/v\n" in info.text
    assert "  MCP_CODER_VENV_DIR: not set\n" in info.text


def test_log_lines() -> None:
    info = _build(version=_versions({"mcp-coder": "0.1.20"}), qt_version="6.9.0")
    python_version = platform.python_version()
    assert info.log_lines[0] == (
        f"mcp-coder hub 0.1.20 (Python {python_version}, Qt 6.9.0)"
    )
    assert info.log_lines[1].startswith(f"environment: {sys.prefix}, mcp-coder ")


def test_text_layout() -> None:
    info = _build(pyside_version="6.8.1", qt_version="6.8.2")
    assert info.text.startswith("Version\n")
    assert "\n\nEnvironment\n" in info.text
    assert f"Python interpreter: {sys.executable}" in info.text
    assert "PySide6: 6.8.1" in info.text
    assert "Qt: 6.8.2" in info.text
