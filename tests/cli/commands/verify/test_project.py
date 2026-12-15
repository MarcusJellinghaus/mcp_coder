"""Tests for the PROJECT section's format_code, Toolkit, leftover-key rows."""

from collections.abc import Callable, Generator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.verify.formatting import RecordingSectionBuilder
from mcp_coder.cli.commands.verify.project import _print_project_section
from mcp_coder.cli.commands.verify.project_toolkit import toolkit_rows
from mcp_coder.install.setup_state import diagnose_setup
from mcp_coder.toolkits.command import CommandToolkit
from mcp_coder.utils.toolkit import VerifyItem
from mcp_coder.utils.toolkit_runner import verify_toolkit
from mcp_coder.utils.verify_render import SectionBuilder
from tests.cli.commands.verify.conftest import (
    _assert_section_aligned,
    _assert_value_at_column,
    _expected_value_column,
    _format_row,
    fake_probes,
    run_verify,
)

_SYMBOLS = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}

VerifyToolkit = Callable[..., list[VerifyItem]]


def _items(*items: VerifyItem, action: str = "format") -> VerifyToolkit:
    """A verify_toolkit stand-in returning *items* for *action*, nothing for the rest."""
    return lambda _l, _p, a: list(items) if a == action else []


# Only the formatter item reports
_FORMATTER_ONLY = _items(VerifyItem("formatter", "ok"))


@pytest.fixture(autouse=True)
def _stub_toolkit() -> Generator[None, None, None]:
    """Stub the toolkit registry with the Python toolkit."""
    from mcp_tools_py.toolkit import PythonToolkit

    with patch(
        "mcp_coder.utils.toolkit_runner._toolkit_class",
        lambda _name: PythonToolkit,
    ):
        yield


def _section(
    project_dir: Path, out: SectionBuilder, verify: VerifyToolkit = verify_toolkit
) -> None:
    """Print the PROJECT section of *project_dir* with the real setup diagnosis."""
    _print_project_section(
        project_dir,
        _SYMBOLS,
        out,
        verify_toolkit=verify,
        diagnose_setup=diagnose_setup,
    )


def _run(
    tmp_path: Path,
    content: str | None,
    capsys: pytest.CaptureFixture[str],
    verify: VerifyToolkit = _FORMATTER_ONLY,
) -> tuple[bool, list[str]]:
    """Write *content* as pyproject.toml (if given), run the section, return result."""
    if content is not None:
        (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
    out = RecordingSectionBuilder()
    _section(tmp_path, out, verify)
    return not out.failed, capsys.readouterr().out.splitlines()


def _row(lines: list[str], label: str) -> str:
    """Return the single row whose label field is *label*."""
    matches = [line for line in lines if line.strip().startswith(label + " ")]
    assert len(matches) == 1, f"expected exactly one {label!r} row, got {matches!r}"
    return matches[0]


def _squash(text: str) -> str:
    """Remove all whitespace, so wrapped rows compare like single lines."""
    return "".join(text.split())


class TestFormatCodeRow:
    """format_code row reflects [tool.mcp-coder] format_code."""

    def test_absent_is_enabled_default(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ok, lines = _run(tmp_path, "[tool.black]\n", capsys)
        assert ok is True
        assert _row(lines, "format_code") == _format_row(
            "format_code", "[OK]", "enabled (default)", indent=2
        )

    def test_true_is_enabled(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ok, lines = _run(
            tmp_path, "[tool.mcp-coder]\nformat_code = true\n[tool.black]\n", capsys
        )
        assert ok is True
        assert _row(lines, "format_code") == _format_row(
            "format_code", "[OK]", "enabled (pyproject.toml)", indent=2
        )

    def test_non_bool_is_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ok, lines = _run(
            tmp_path, '[tool.mcp-coder]\nformat_code = "false"\n[tool.black]\n', capsys
        )
        assert ok is False
        assert "[ERR]" in _row(lines, "format_code")

    def test_false_is_disabled(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ok, lines = _run(tmp_path, "[tool.mcp-coder]\nformat_code = false\n", capsys)
        assert ok is True
        assert _row(lines, "format_code") == _format_row(
            "format_code", "[OK]", "disabled (pyproject.toml)", indent=2
        )

    def test_mcp_coder_toml_only_names_source(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "mcp-coder.toml").write_text(
            "[tool.mcp-coder]\nformat_code = false\n"
            '[tool.mcp-coder.toolkit]\ntoolkit = "mcp-tools-py"\n',
            encoding="utf-8",
        )
        ok, lines = _run(tmp_path, None, capsys)
        assert ok is True
        assert _row(lines, "format_code") == _format_row(
            "format_code", "[OK]", "disabled (mcp-coder.toml)", indent=2
        )

    def test_no_files_is_enabled_default(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _, lines = _run(tmp_path, None, capsys)
        assert _row(lines, "format_code") == _format_row(
            "format_code", "[OK]", "enabled (default)", indent=2
        )

    def test_non_bool_in_mcp_coder_toml_is_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "mcp-coder.toml").write_text(
            '[tool.mcp-coder]\nformat_code = "no"\n'
            '[tool.mcp-coder.toolkit]\ntoolkit = "mcp-tools-py"\n',
            encoding="utf-8",
        )
        ok, lines = _run(tmp_path, None, capsys)
        assert ok is False
        row = _row(lines, "format_code")
        assert row.startswith("  format_code ")
        assert "[ERR]" in row


class TestLegacyKeyRow:
    """Leftover [tool.mcp-coder.implement] format_code is an [ERR]."""

    def test_leftover_key_is_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ok, lines = _run(
            tmp_path,
            "[tool.mcp-coder.implement]\nformat_code = true\n[tool.black]\n",
            capsys,
        )
        assert ok is False
        row = _row(lines, "legacy format_code")
        assert "[ERR]" in row
        assert "[tool.mcp-coder] format_code" in row

    def test_no_leftover_key_no_row(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _, lines = _run(tmp_path, "[tool.black]\n", capsys)
        assert not any("legacy format_code" in line for line in lines)


class TestToolkitRows:
    """Toolkit row and the toolkit's own verify items."""

    def test_default_toolkit_row(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ok, lines = _run(tmp_path, "[tool.black]\n", capsys)
        assert ok is True
        assert _row(lines, "Toolkit") == _format_row(
            "Toolkit", "[OK]", "mcp-tools-py (pyproject.toml)", indent=2
        )

    def test_toolkit_table_in_pyproject_names_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _, lines = _run(
            tmp_path, '[tool.mcp-coder.toolkit]\ntoolkit = "mcp-tools-py"\n', capsys
        )
        row = _row(lines, "Toolkit")
        assert "[OK]" in row
        assert "mcp-tools-py (pyproject.toml)" in row

    def test_formatter_item_shown(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        verify = _items(VerifyItem("ruff", "ok"), VerifyItem("formatter", "error", "x"))
        ok, lines = _run(tmp_path, "[tool.black]\n", capsys, verify)
        assert ok is False
        assert "    format" in lines
        assert _row(lines, "ruff") == _format_row("ruff", "[OK]", "ok", indent=6)
        assert _row(lines, "formatter") == _format_row(
            "formatter", "[ERR]", "x", indent=6
        )

    def test_error_item_fails_section(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        verify = _items(VerifyItem("ruff", "error", "ruff not available"))
        ok, lines = _run(tmp_path, "[tool.black]\n", capsys, verify)
        assert ok is False
        assert _row(lines, "ruff") == _format_row(
            "ruff", "[ERR]", "ruff not available", indent=6
        )

    def test_warning_item_does_not_fail(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        verify = _items(VerifyItem("mypy", "warning", "old"), action="check")
        ok, lines = _run(tmp_path, "[tool.black]\n", capsys, verify)
        assert ok is True
        assert "    check" in lines
        assert _row(lines, "mypy") == _format_row("mypy", "[WARN]", "old", indent=6)

    def test_invalid_config_is_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ok, lines = _run(
            tmp_path, "[tool.black]\n[tool.mcp-coder.toolkit]\nbogus = 1\n", capsys
        )
        assert ok is False
        row = _row(lines, "Toolkit")
        assert "[ERR]" in row
        assert "bogus" in row

    def test_verify_raising_is_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def _raise(_l: object, _p: object, action: str) -> list[VerifyItem]:
            if action == "format":
                raise ValueError("verify failed: boom")
            return []

        ok, lines = _run(tmp_path, "[tool.black]\n", capsys, _raise)
        assert ok is False
        assert "[OK]" in _row(lines, "Toolkit")
        format_at = lines.index("    format")
        row = _row(lines, "verify")
        assert lines.index(row) == format_at + 1
        assert "[ERR]" in row
        assert "boom" in row

    def test_toolkit_item_row_aligns_with_section(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        toolkit_with_ruff: VerifyToolkit,
    ) -> None:
        _, lines = _run(tmp_path, "[tool.black]\n", capsys, toolkit_with_ruff)
        assert _row(lines, "ruff").startswith("      ruff ")
        assert _row(lines, "format_code").startswith("  format_code ")
        assert _row(lines, "Project config").startswith("  Project config ")
        assert _assert_section_aligned("\n".join(lines)) >= 3

    def test_mcp_coder_toml_without_pyproject(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "mcp-coder.toml").write_text(
            '[tool.mcp-coder.toolkit]\ntoolkit = "mcp-tools-py"\n', encoding="utf-8"
        )
        _, lines = _run(tmp_path, None, capsys)
        assert _row(lines, "Toolkit") == _format_row(
            "Toolkit", "[OK]", "mcp-tools-py (mcp-coder.toml)", indent=2
        )


_COMMAND_TOML = (
    '[tool.mcp-coder.toolkit]\ntoolkit = "command"\n'
    "[tool.mcp-coder.toolkit.command.format]\n"
    'apply = [{argv = ["fakenpm", "fmt"]}]\n'
    "[tool.mcp-coder.toolkit.command.check]\n"
    'quick = [{argv = ["fakenpm", "lint"]}]\n'
    'standard = [{argv = ["fakenpm", "lint"]}]\n'
    "[tool.mcp-coder.toolkit.command.test]\n"
    'quick = [{argv = ["fakenpm", "test"]}]\n'
    'standard = [{argv = ["fakenpm", "test"]}]\n'
    'unattended = [{argv = ["fakenpm", "test"]}]\n'
)


@pytest.fixture
def command_project(tmp_path: Path, fake_npm: Path) -> Generator[Path, None, None]:
    """A ``command`` toolkit project with only ``mcp-coder.toml``, real verify.

    Declares every depth the default bindings request.
    """
    for name in ("fmt", "lint", "test"):
        (fake_npm / f"{name}.py").write_text("", encoding="utf-8")
    (tmp_path / "mcp-coder.toml").write_text(_COMMAND_TOML, encoding="utf-8")
    with patch(
        "mcp_coder.utils.toolkit_runner._toolkit_class",
        lambda _name: CommandToolkit,
    ):
        yield tmp_path


class TestCommandToolkitGating:
    """Format verify only where it applies; no Formatter row."""

    def test_command_project_has_no_formatter_row(
        self, command_project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        out = RecordingSectionBuilder()
        _section(command_project, out)
        lines = capsys.readouterr().out.splitlines()
        assert not out.failed
        assert not any(line.strip().startswith("Formatter ") for line in lines)
        assert not any("[ERR]" in line for line in lines)
        assert _row(lines, "Toolkit") == _format_row(
            "Toolkit", "[OK]", "command (mcp-coder.toml)", indent=2
        )
        assert _row(lines, "Project config") == _format_row(
            "Project config", "[OK]", "mcp-coder.toml", indent=2
        )
        assert not any("pyproject.toml" in line for line in lines)
        assert not any("Language" in line or "[Python]" in line for line in lines)

    def test_empty_commit_binding_skips_verify(
        self, command_project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (command_project / "mcp-coder.toml").write_text(
            _COMMAND_TOML.replace(
                "[tool.mcp-coder.toolkit.command",
                "[tool.mcp-coder.toolkit.bindings]\ncommit = []\n"
                "[tool.mcp-coder.toolkit.command",
                1,
            ),
            encoding="utf-8",
        )
        mock_verify = MagicMock(return_value=[])
        ok = toolkit_rows(
            command_project, _SYMBOLS, SectionBuilder(), verify_toolkit=mock_verify
        )
        assert ok is True
        assert [c.args[2] for c in mock_verify.call_args_list] == ["check", "test"]
        assert "command" in _row(capsys.readouterr().out.splitlines(), "Toolkit")

    def test_format_code_false_skips_verify(self, command_project: Path) -> None:
        (command_project / "pyproject.toml").write_text(
            "[tool.mcp-coder]\nformat_code = false\n", encoding="utf-8"
        )
        mock_verify = MagicMock(return_value=[])
        ok = toolkit_rows(
            command_project, _SYMBOLS, SectionBuilder(), verify_toolkit=mock_verify
        )
        assert ok is True
        assert [c.args[2] for c in mock_verify.call_args_list] == ["check", "test"]

    def test_broken_command_config_is_error(
        self, command_project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (command_project / "mcp-coder.toml").write_text(
            _COMMAND_TOML.replace(
                "[tool.mcp-coder.toolkit.command.format]",
                "[tool.mcp-coder.toolkit.command]\nbogus = 1\n"
                "[tool.mcp-coder.toolkit.command.format]",
            ),
            encoding="utf-8",
        )
        ok = toolkit_rows(
            command_project, _SYMBOLS, SectionBuilder(), verify_toolkit=verify_toolkit
        )
        assert ok is False
        errors = [
            line for line in capsys.readouterr().out.splitlines() if "[ERR]" in line
        ]
        assert any("unknown top-level key 'bogus'" in line for line in errors)
        out = RecordingSectionBuilder()
        _section(command_project, out)
        assert out.failed


class TestProjectLayout:
    """One flat PROJECT layout, whichever config files the repo has."""

    def test_both_files_order(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "mcp-coder.toml").write_text(
            '[tool.mcp-coder]\nbogus = 1\n[tool.mcp-coder.toolkit]\ntoolkit = "mcp-tools-py"\n',
            encoding="utf-8",
        )
        _, lines = _run(
            tmp_path,
            "[tool.mcp-coder.implement]\nformat_code = true\ncheck_type_hints = true\n",
            capsys,
        )
        assert _row(lines, "Project config") == _format_row(
            "Project config", "[OK]", "pyproject.toml, mcp-coder.toml", indent=2
        )
        labels = [
            "Project config",
            "format_code",
            "Toolkit",
            "Setup",
            "legacy format_code",
            "check_type_hints",
            "mcp-coder.toml",
        ]
        rows = [_row(lines, label) for label in labels]
        indices = [lines.index(row) for row in rows]
        assert indices == sorted(indices)
        assert len(set(indices)) == len(indices)
        for row in rows:
            assert row.startswith("  ") and not row[2].isspace(), row


class TestExecuteVerifyProjectExit:
    """verify feeds the PROJECT result into the exit code."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [("[tool.black]\n", 0), ('[tool.mcp-coder]\nformat_code = "no"\n', 1)],
        ids=["project-ok", "project-err"],
    )
    def test_project_result_drives_exit_code(
        self, tmp_path: Path, content: str, expected: int
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
        assert run_verify(fake_probes(), project_dir=str(tmp_path)) == expected

    @pytest.mark.real_toolkit_config
    def test_no_toolkit_configured_exits_1(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert run_verify(fake_probes(), project_dir=str(tmp_path)) == 1
        toolkit = _row(capsys.readouterr().out.splitlines(), "Toolkit")
        assert "[ERR]" in toolkit
        assert "No [tool.mcp-coder.toolkit] table" in toolkit


_IMPLEMENT_RETIRED = "[tool.mcp-coder.implement] is retired and ignored"


class TestNonTableConfigVerify:
    """A non-table tool / mcp-coder / implement / install never crashes verify."""

    @pytest.mark.parametrize(
        ("content", "fragment", "exit_code"),
        [
            ("tool = 1\n", "cannot be parsed", 1),
            ("[tool]\nmcp-coder = 1\n", "cannot be parsed", 1),
            ("[tool.mcp-coder]\nimplement = 1\n", _IMPLEMENT_RETIRED, 0),
            ('[tool.mcp-coder]\nimplement = "format_code"\n', _IMPLEMENT_RETIRED, 0),
            ('[tool.mcp-coder]\nimplement = ["format_code"]\n', _IMPLEMENT_RETIRED, 0),
            (
                "[tool.mcp-coder]\ninstall = 1\n",
                "[tool.mcp-coder.install] is not a table",
                0,
            ),
            (
                "[tool.mcp-coder]\ninstall-from-github = 1\n",
                "[tool.mcp-coder.install-from-github] is not a table",
                0,
            ),
        ],
        ids=[
            "tool",
            "mcp-coder",
            "implement-int",
            "implement-str",
            "implement-list",
            "install",
            "install-from-github",
        ],
    )
    def test_verify_reports_and_continues(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        content: str,
        fragment: str,
        exit_code: int,
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
        code = run_verify(fake_probes(), project_dir=str(tmp_path))
        out = capsys.readouterr().out
        lines = out.splitlines()

        assert code == exit_code
        assert _squash(fragment) in _squash(out)
        assert "legacy format_code" not in out
        assert any(line.startswith("=== GIT ") for line in lines)
        if fragment == "cannot be parsed":
            assert "[ERR]" in _row(lines, "Toolkit")
            assert "[ERR]" in _row(lines, "Setup")


def _project_section(
    project_dir: Path, symbols: dict[str, str], out: SectionBuilder
) -> None:
    """Print the PROJECT section; the toolkit's verify returns no items."""
    _print_project_section(
        project_dir,
        symbols,
        out,
        verify_toolkit=lambda _l, _p, _a: [],
        diagnose_setup=diagnose_setup,
    )


class TestProjectSection:
    """Tests for the _print_project_section helper."""

    def test_project_section_python_both_enabled(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """format_code = true shows [OK] enabled; no check_type_hints row."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            "[tool.mcp-coder]\nformat_code = true\n",
            encoding="utf-8",
        )
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        _project_section(tmp_path, symbols, SectionBuilder())
        out = capsys.readouterr().out
        assert "=== PROJECT" in out
        assert _format_row("Project config", "[OK]", "pyproject.toml", indent=2) in out
        assert (
            _format_row("format_code", "[OK]", "enabled (pyproject.toml)", indent=2)
            in out
        )
        assert "Language" not in out
        assert "[Python]" not in out
        assert "check_type_hints" not in out

    def test_project_section_python_defaults(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """No mcp-coder keys: format_code is enabled by default."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text("[project]\nname = 'demo'\n", encoding="utf-8")
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        _project_section(tmp_path, symbols, SectionBuilder())
        out = capsys.readouterr().out
        assert _format_row("Project config", "[OK]", "pyproject.toml", indent=2) in out
        assert _format_row("format_code", "[OK]", "enabled (default)", indent=2) in out
        assert "Language" not in out
        assert "[Python]" not in out
        assert "check_type_hints" not in out
        assert "not configured" not in out

    def test_project_section_leftover_type_hints_key(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A leftover check_type_hints = true is reported as retired."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            "[tool.mcp-coder.implement]\ncheck_type_hints = true\n",
            encoding="utf-8",
        )
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        _project_section(tmp_path, symbols, SectionBuilder())
        out = capsys.readouterr().out
        line = next(line for line in out.splitlines() if "check_type_hints" in line)
        assert "[WARN]" in line
        assert "retired; remove it" in line

    def test_project_section_no_config_files(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """No config file: Project config is [WARN] none, exit-neutral."""
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        rec = RecordingSectionBuilder()
        _project_section(tmp_path, symbols, rec)
        out = capsys.readouterr().out
        assert _format_row("Project config", "[WARN]", "none", indent=2) in out
        assert not rec.failed
        assert "Language" not in out
        assert "[Python]" not in out

    def test_format_code_aligns_with_check_type_hints(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """format_code and check_type_hints values land at the same column."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            "[tool.mcp-coder.implement]\ncheck_type_hints = true\n", encoding="utf-8"
        )
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        _project_section(tmp_path, symbols, SectionBuilder())
        lines = capsys.readouterr().out.splitlines()
        format_code_line = next(line for line in lines if "format_code" in line)
        check_type_hints_line = next(
            line for line in lines if "check_type_hints" in line
        )
        expected_col = _expected_value_column()
        for line in (format_code_line, check_type_hints_line):
            _assert_value_at_column(line, expected_col)
