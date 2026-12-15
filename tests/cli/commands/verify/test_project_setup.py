"""Tests for the PROJECT section's Setup row (``project_setup.setup_rows``)."""

from collections.abc import Callable, Generator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.verify.formatting import RecordingSectionBuilder
from mcp_coder.cli.commands.verify.project import _print_project_section
from mcp_coder.cli.commands.verify.project_setup import claude_settings_rows, setup_rows
from mcp_coder.install.setup_state import (
    RECORD_NOT_IGNORED,
    SetupCheckError,
    SetupCheckResult,
    diagnose_setup,
)
from mcp_coder.llm.claude_settings import EnvOverride
from mcp_coder.utils.executable import venv_search_path
from mcp_coder.utils.verify_render import SectionBuilder, hint_row, render_rows

from .conftest import _format_row

_SYMBOLS = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
_MODULE = "mcp_coder.install.setup_state"

_NPM_CI = '[tool.mcp-coder.setup]\nsteps = [{ argv = ["npm", "ci"] }]\n'
_PYTHON_THEN_LINT = (
    "[tool.mcp-coder.setup]\n"
    'steps = [{ builtin = "python" }, { argv = ["pre-commit", "install"] }]\n'
)


@pytest.fixture(autouse=True)
def checker() -> Generator[MagicMock, None, None]:
    """Patch check_setup in the module; the setup is current by default."""
    with patch(
        f"{_MODULE}.check_setup", return_value=SetupCheckResult("current")
    ) as mock:
        yield mock


@pytest.fixture
def resolver() -> Generator[MagicMock, None, None]:
    """Patch resolve_executable in the module; resolves everything by default."""
    with patch(f"{_MODULE}.resolve_executable", return_value="/bin/x") as mock:
        yield mock


@pytest.fixture
def no_venv() -> Generator[None, None, None]:
    """The project has no venv interpreter."""
    with patch(f"{_MODULE}.venv_python", return_value=None):
        yield


@pytest.fixture
def with_venv(tmp_path: Path) -> Generator[None, None, None]:
    """The project has a venv interpreter."""
    with patch(f"{_MODULE}.venv_python", return_value=tmp_path / "python"):
        yield


def _run(
    tmp_path: Path,
    content: str | None,
    capsys: pytest.CaptureFixture[str],
    file_name: str = "mcp-coder.toml",
    indent: int = 4,
) -> tuple[bool, list[str]]:
    """Write *content* to *file_name* (if given), add the rows, return result."""
    if content is not None:
        (tmp_path / file_name).write_text(content, encoding="utf-8")
    ok = setup_rows(
        tmp_path, _SYMBOLS, SectionBuilder(), indent=indent, diagnose=diagnose_setup
    )
    return ok, capsys.readouterr().out.splitlines()


@pytest.mark.usefixtures("no_venv")
class TestSetupRow:
    """Summary row and config errors."""

    def test_valid_npm_config_is_ok(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        ok, lines = _run(tmp_path, _NPM_CI, capsys)
        assert ok is True
        assert lines == [
            _format_row(
                "Setup", "[OK]", "1 step(s) from mcp-coder.toml; current", indent=4
            )
        ]
        resolver.assert_called_once_with("npm", tmp_path, path=None)

    def test_broken_config_is_error(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        ok, lines = _run(tmp_path, "[tool.mcp-coder.setup]\nbogus = 1\n", capsys)
        assert ok is False
        assert len(lines) == 1
        assert lines[0].startswith("    Setup ")
        assert "[ERR]" in lines[0]
        assert "Unknown [tool.mcp-coder.setup] key 'bogus'" in lines[0]
        resolver.assert_not_called()

    def test_no_table_no_pyproject_nothing_to_do(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        ok, lines = _run(tmp_path, None, capsys, indent=2)
        assert ok is True
        assert lines == [_format_row("Setup", "[OK]", "nothing to do", indent=2)]
        resolver.assert_not_called()

    def test_no_steps_ignores_check_result(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        checker: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        checker.return_value = SetupCheckResult("no_record")
        ok, lines = _run(tmp_path, "[tool.mcp-coder.setup]\nsteps = []\n", capsys)
        assert ok is True
        assert lines == [_format_row("Setup", "[OK]", "nothing to do", indent=4)]
        resolver.assert_not_called()

    def test_pyproject_without_table_is_default(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        ok, lines = _run(tmp_path, "[project]\n", capsys, file_name="pyproject.toml")
        assert ok is True
        assert lines == [
            _format_row("Setup", "[OK]", "default: python built-in; current", indent=4)
        ]
        resolver.assert_not_called()


@pytest.mark.usefixtures("no_venv")
class TestUnresolvedBeforePython:
    """An unresolvable argv[0] not preceded by the python built-in is an error."""

    def test_without_builtin_is_error(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        resolver.return_value = None
        ok, lines = _run(tmp_path, _NPM_CI, capsys)
        assert ok is False
        assert lines == [
            _format_row(
                "Setup", "[ERR]", "1 step(s) from mcp-coder.toml; current", indent=4
            ),
            _format_row("", "[ERR]", "npm ci: 'npm' not found", indent=6),
        ]

    def test_before_builtin_is_error(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        resolver.return_value = None
        content = (
            "[tool.mcp-coder.setup]\n"
            'steps = [{ argv = ["npm", "ci"], name = "deps" }, '
            '{ builtin = "python" }]\n'
        )
        ok, lines = _run(tmp_path, content, capsys)
        assert ok is False
        assert lines[1] == _format_row("", "[ERR]", "deps: 'npm' not found", indent=6)
        resolver.assert_called_once_with("npm", tmp_path, path=None)


class TestUnresolvedAfterPython:
    """After the python built-in, argv[0] is looked up venv-first."""

    @pytest.mark.usefixtures("no_venv")
    def test_no_venv_interpreter_is_warning(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        resolver.return_value = None
        ok, lines = _run(tmp_path, _PYTHON_THEN_LINT, capsys)
        assert ok is True
        assert lines == [
            _format_row(
                "Setup", "[WARN]", "2 step(s) from mcp-coder.toml; current", indent=4
            ),
            _format_row(
                "", "[WARN]", "pre-commit install: 'pre-commit' not found", indent=6
            ),
        ]
        resolver.assert_called_once_with(
            "pre-commit", tmp_path, path=venv_search_path(tmp_path)
        )

    @pytest.mark.usefixtures("with_venv")
    def test_with_venv_interpreter_is_error(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        resolver.return_value = None
        ok, lines = _run(tmp_path, _PYTHON_THEN_LINT, capsys)
        assert ok is False
        assert "[ERR]" in lines[0]
        assert lines[1] == _format_row(
            "", "[ERR]", "pre-commit install: 'pre-commit' not found", indent=6
        )
        resolver.assert_called_once_with(
            "pre-commit", tmp_path, path=venv_search_path(tmp_path)
        )

    @pytest.mark.usefixtures("with_venv")
    def test_resolved_is_ok(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        ok, lines = _run(tmp_path, _PYTHON_THEN_LINT, capsys)
        assert ok is True
        assert lines == [
            _format_row(
                "Setup", "[OK]", "2 step(s) from mcp-coder.toml; current", indent=4
            )
        ]


_NPM_CHECK = (
    "[tool.mcp-coder.setup]\n"
    'steps = [{ argv = ["npm", "ci"], check = ["npm-check"] }]\n'
)
_PYTHON_THEN_CHECK = (
    "[tool.mcp-coder.setup]\n"
    'steps = [{ builtin = "python" }, '
    '{ argv = ["pre-commit", "install"], check = ["pc-check"] }]\n'
)


def _unresolved(*names: str) -> Callable[..., str | None]:
    """Return a resolve_executable side effect that fails for *names* only."""

    def _resolve(name: str, _project_dir: Path, path: str | None = None) -> str | None:
        del path
        return None if name in names else "/bin/x"

    return _resolve


@pytest.mark.usefixtures("no_venv", "resolver")
class TestSetupState:
    """The state from check_setup in the summary and as sub-rows."""

    def test_check_setup_called_without_skip_overrides(
        self,
        tmp_path: Path,
        checker: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _run(tmp_path, _NPM_CI, capsys)
        checker.assert_called_once()
        assert checker.call_args.args[0] == tmp_path
        assert checker.call_args.kwargs == {"skip_overrides": False}

    def test_no_record_is_warning(
        self,
        tmp_path: Path,
        checker: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        checker.return_value = SetupCheckResult("no_record")
        ok, lines = _run(tmp_path, "[project]\n", capsys, file_name="pyproject.toml")
        assert ok is True
        assert lines == [
            _format_row(
                "Setup", "[WARN]", "default: python built-in; no record", indent=4
            )
        ]

    def test_no_record_shows_cause(
        self,
        tmp_path: Path,
        checker: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        checker.return_value = SetupCheckResult("no_record", RECORD_NOT_IGNORED)
        ok, lines = _run(tmp_path, _NPM_CI, capsys)
        assert ok is True
        assert lines == [
            _format_row(
                "Setup",
                "[WARN]",
                f"1 step(s) from mcp-coder.toml; no record: {RECORD_NOT_IGNORED}",
                indent=4,
            )
        ]

    def test_outdated_is_warning(
        self,
        tmp_path: Path,
        checker: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        checker.return_value = SetupCheckResult("outdated", "package-lock.json changed")
        ok, lines = _run(tmp_path, _NPM_CI, capsys)
        assert ok is True
        assert lines == [
            _format_row(
                "Setup",
                "[WARN]",
                "1 step(s) from mcp-coder.toml; outdated: package-lock.json changed",
                indent=4,
            )
        ]

    def test_check_timeout_is_warning_sub_row(
        self,
        tmp_path: Path,
        checker: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        checker.side_effect = SetupCheckError(
            "npm ci: check timed out after 60s", timed_out=True
        )
        ok, lines = _run(tmp_path, _NPM_CHECK, capsys)
        assert ok is True
        assert lines == [
            _format_row("Setup", "[WARN]", "1 step(s) from mcp-coder.toml", indent=4),
            _format_row("", "[WARN]", "npm ci: check timed out after 60s", indent=6),
        ]

    def test_check_cannot_start_is_error_sub_row(
        self,
        tmp_path: Path,
        checker: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        checker.side_effect = SetupCheckError(
            "npm ci: check failed to start", timed_out=False
        )
        ok, lines = _run(tmp_path, _NPM_CHECK, capsys)
        assert ok is False
        assert lines == [
            _format_row("Setup", "[ERR]", "1 step(s) from mcp-coder.toml", indent=4),
            _format_row("", "[ERR]", "npm ci: check failed to start", indent=6),
        ]


class TestStaticCheckAndInputs:
    """check[0] is resolved like argv[0]; declared inputs must exist."""

    @pytest.mark.usefixtures("no_venv")
    def test_check_unresolvable_is_error(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        resolver.side_effect = _unresolved("npm-check")
        ok, lines = _run(tmp_path, _NPM_CHECK, capsys)
        assert ok is False
        assert lines[1:] == [
            _format_row("", "[ERR]", "npm ci: check 'npm-check' not found", indent=6)
        ]
        assert "[ERR]" in lines[0]
        resolver.assert_any_call("npm-check", tmp_path, path=None)

    @pytest.mark.usefixtures("no_venv")
    def test_check_unresolvable_after_python_without_venv_is_warning(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        resolver.side_effect = _unresolved("pc-check")
        ok, lines = _run(tmp_path, _PYTHON_THEN_CHECK, capsys)
        assert ok is True
        assert lines == [
            _format_row(
                "Setup", "[WARN]", "2 step(s) from mcp-coder.toml; current", indent=4
            ),
            _format_row(
                "", "[WARN]", "pre-commit install: check 'pc-check' not found", indent=6
            ),
        ]
        resolver.assert_any_call("pc-check", tmp_path, path=venv_search_path(tmp_path))

    @pytest.mark.usefixtures("no_venv")
    def test_check_not_found_error_shown_once(
        self,
        tmp_path: Path,
        resolver: MagicMock,
        checker: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        resolver.side_effect = _unresolved("npm-check")
        message = "npm ci: check 'npm-check' not found"
        checker.side_effect = SetupCheckError(message, timed_out=False)
        ok, lines = _run(tmp_path, _NPM_CHECK, capsys)
        assert ok is False
        assert lines == [
            _format_row("Setup", "[ERR]", "1 step(s) from mcp-coder.toml", indent=4),
            _format_row("", "[ERR]", message, indent=6),
        ]

    @pytest.mark.usefixtures("no_venv", "resolver")
    def test_missing_input_is_warning(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "present.txt").write_text("x", encoding="utf-8")
        content = (
            "[tool.mcp-coder.setup]\n"
            'steps = [{ argv = ["npm", "ci"], '
            'inputs = ["present.txt", "package-lock.json"] }]\n'
        )
        ok, lines = _run(tmp_path, content, capsys)
        assert ok is True
        assert lines == [
            _format_row(
                "Setup", "[WARN]", "1 step(s) from mcp-coder.toml; current", indent=4
            ),
            _format_row(
                "", "[WARN]", "npm ci: input 'package-lock.json' not found", indent=6
            ),
        ]


@pytest.mark.usefixtures("no_venv")
class TestProjectSectionWiring:
    """The PROJECT section shows the Setup row at indent 2, with or without pyproject.toml."""

    @staticmethod
    def _section(project_dir: Path, out: SectionBuilder) -> None:
        """Print the PROJECT section; the toolkit's verify returns no items."""
        _print_project_section(
            project_dir,
            _SYMBOLS,
            out,
            verify_toolkit=lambda _l, _p, _a: [],
            diagnose_setup=diagnose_setup,
        )

    @pytest.mark.parametrize(
        ("pyproject", "indent", "summary"),
        [(False, 2, "nothing to do"), (True, 2, "default: python built-in; current")],
    )
    def test_setup_row_present(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        pyproject: bool,
        indent: int,
        summary: str,
    ) -> None:
        if pyproject:
            (tmp_path / "pyproject.toml").write_text("[tool.black]\n", encoding="utf-8")
        self._section(tmp_path, SectionBuilder())
        rows = [
            line
            for line in capsys.readouterr().out.splitlines()
            if line.strip().startswith("Setup ")
        ]
        assert len(rows) == 1
        assert rows[0].startswith(" " * indent + "Setup ")
        assert rows[0].split() == ["Setup", "[OK]", *summary.split()]

    def test_setup_error_fails_section(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            "[tool.black]\n[tool.mcp-coder.setup]\nbogus = 1\n", encoding="utf-8"
        )
        out = RecordingSectionBuilder()
        self._section(tmp_path, out)
        assert out.failed
        assert "bogus" in capsys.readouterr().out


class TestClaudeSettingsRows:
    """One [ERR] row + hint per override, one [WARN] row per unreadable file."""

    def test_override_is_error_with_hint(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        override = EnvOverride("~/.claude/settings.json", "VIRTUAL_ENV")
        ok = claude_settings_rows([override], [], _SYMBOLS, SectionBuilder())
        assert ok is False
        assert capsys.readouterr().out.splitlines() == [
            _format_row(
                "Claude settings",
                "[ERR]",
                "~/.claude/settings.json: env.VIRTUAL_ENV overrides the"
                " launcher's value",
                indent=4,
            ),
            *render_rows(
                [hint_row("-> remove key VIRTUAL_ENV from ~/.claude/settings.json")]
            ),
        ]

    def test_warning_only_is_ok(self, capsys: pytest.CaptureFixture[str]) -> None:
        warning = "Cannot read Claude settings ~/x.json: bad JSON"
        ok = claude_settings_rows([], [warning], _SYMBOLS, SectionBuilder(), indent=2)
        assert ok is True
        assert capsys.readouterr().out.splitlines() == [
            _format_row("Claude settings", "[WARN]", warning, indent=2)
        ]

    def test_nothing_found_adds_no_rows(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert claude_settings_rows([], [], _SYMBOLS, SectionBuilder()) is True
        assert capsys.readouterr().out == ""
