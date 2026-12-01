"""Unit tests for tools/read_github_deps.py."""

from __future__ import annotations

import importlib.util
import sys
import textwrap
from pathlib import Path
from types import ModuleType

import pytest

_TOOL_PY = Path(__file__).resolve().parents[2] / "tools" / "read_github_deps.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("read_github_deps", _TOOL_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


read_github_deps = _load()


def _write_pyproject(tmp_path: Path, content: str) -> None:
    (tmp_path / "pyproject.toml").write_text(textwrap.dedent(content), encoding="utf-8")


def test_packages_generates_install_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Existing 'packages' key produces 'uv pip install "pkg"' lines."""
    _write_pyproject(
        tmp_path,
        """\
        [tool.mcp-coder.install-from-github]
        packages = ["pkg-a @ git+https://github.com/org/pkg-a.git"]
        """,
    )
    read_github_deps.main(project_dir=tmp_path)
    out = capsys.readouterr().out
    assert 'uv pip install "pkg-a @ git+https://github.com/org/pkg-a.git"' in out


def test_packages_no_deps_generates_no_deps_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """'packages-no-deps' key produces 'uv pip install --no-deps "pkg"' lines."""
    _write_pyproject(
        tmp_path,
        """\
        [tool.mcp-coder.install-from-github]
        packages-no-deps = ["pkg-b @ git+https://github.com/org/pkg-b.git"]
        """,
    )
    read_github_deps.main(project_dir=tmp_path)
    out = capsys.readouterr().out
    assert (
        'uv pip install --no-deps "pkg-b @ git+https://github.com/org/pkg-b.git"' in out
    )


def test_both_packages_and_no_deps(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both keys produce correct commands (packages first, then no-deps)."""
    _write_pyproject(
        tmp_path,
        """\
        [tool.mcp-coder.install-from-github]
        packages = ["pkg-a @ git+https://github.com/org/pkg-a.git"]
        packages-no-deps = ["pkg-b @ git+https://github.com/org/pkg-b.git"]
        """,
    )
    read_github_deps.main(project_dir=tmp_path)
    out = capsys.readouterr().out
    lines = out.strip().splitlines()
    assert len(lines) == 2
    assert 'uv pip install "pkg-a @ git+https://github.com/org/pkg-a.git"' in lines[0]
    assert (
        'uv pip install --no-deps "pkg-b @ git+https://github.com/org/pkg-b.git"'
        in lines[1]
    )


def test_missing_pyproject_returns_silently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """When pyproject.toml doesn't exist, no output, no error."""
    read_github_deps.main(project_dir=tmp_path)
    out = capsys.readouterr().out
    assert out == ""


def test_empty_config_returns_silently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """When install-from-github section is absent, no output."""
    _write_pyproject(
        tmp_path,
        """\
        [tool.mcp-coder]
        name = "test"
        """,
    )
    read_github_deps.main(project_dir=tmp_path)
    out = capsys.readouterr().out
    assert out == ""


def test_multiple_packages_grouped_in_one_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Multiple 'packages' entries are joined into a single install command."""
    _write_pyproject(
        tmp_path,
        """\
        [tool.mcp-coder.install-from-github]
        packages = ["pkg-a @ git+https://github.com/org/pkg-a.git", "pkg-b @ git+https://github.com/org/pkg-b.git"]
        """,
    )
    read_github_deps.main(project_dir=tmp_path)
    out = capsys.readouterr().out
    lines = out.strip().splitlines()
    assert len(lines) == 1
    assert '"pkg-a @ git+https://github.com/org/pkg-a.git"' in lines[0]
    assert '"pkg-b @ git+https://github.com/org/pkg-b.git"' in lines[0]


def test_specs_prints_one_spec_per_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """--specs prints each `packages` spec on its own line and omits packages-no-deps."""
    _write_pyproject(
        tmp_path,
        """\
        [tool.mcp-coder.install-from-github]
        packages = ["pkg-a @ git+https://github.com/org/pkg-a.git", "pkg-b @ git+https://github.com/org/pkg-b.git"]
        packages-no-deps = ["pkg-c @ git+https://github.com/org/pkg-c.git"]
        """,
    )
    monkeypatch.setattr(sys, "argv", ["read_github_deps.py", "--specs"])
    read_github_deps.main(project_dir=tmp_path)
    assert capsys.readouterr().out.splitlines() == [
        "pkg-a @ git+https://github.com/org/pkg-a.git",
        "pkg-b @ git+https://github.com/org/pkg-b.git",
    ]
