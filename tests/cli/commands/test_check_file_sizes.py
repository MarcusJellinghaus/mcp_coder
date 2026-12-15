"""Tests for check file-size CLI command."""

import argparse
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.checks.file_sizes import CheckResult, FileMetrics


def _args(project_dir: Path | None, **overrides: object) -> argparse.Namespace:
    """Build the namespace the parser produces, with per-test overrides."""
    values: dict[str, object] = {
        "project_dir": str(project_dir) if project_dir else None,
        "max_lines": 600,
        "allowlist_file": ".large-files-allowlist",
        "show_allowlisted": False,
        "update_allowlist": False,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _passing_result(allowlisted_count: int = 0) -> CheckResult:
    return CheckResult(
        passed=True,
        violations=[],
        total_files_checked=10,
        allowlisted_count=allowlisted_count,
        stale_entries=[],
    )


class TestCheckFileSizesCommand:
    """Test the check file-size CLI command handler."""

    @patch("mcp_coder.cli.commands.check_file_sizes.check_file_sizes")
    @patch("mcp_coder.cli.commands.check_file_sizes.load_allowlist")
    def test_returns_zero_on_pass(
        self, mock_load: MagicMock, mock_check: MagicMock, tmp_path: Path
    ) -> None:
        """Test exit code 0 when all files pass."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        mock_load.return_value = set()
        mock_check.return_value = _passing_result()

        result = execute_check_file_sizes(_args(tmp_path))

        assert result == 0
        mock_load.assert_called_once()
        mock_check.assert_called_once()

    @patch("mcp_coder.cli.commands.check_file_sizes.check_file_sizes")
    @patch("mcp_coder.cli.commands.check_file_sizes.load_allowlist")
    def test_returns_one_on_violations(
        self, mock_load: MagicMock, mock_check: MagicMock, tmp_path: Path
    ) -> None:
        """Test exit code 1 when violations found."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        mock_load.return_value = set()
        mock_check.return_value = CheckResult(
            passed=False,
            violations=[FileMetrics(path="src/big_file.py", line_count=800)],
            total_files_checked=10,
            allowlisted_count=0,
            stale_entries=[],
        )

        result = execute_check_file_sizes(_args(tmp_path))

        assert result == 1
        mock_check.assert_called_once()

    @patch("mcp_coder.cli.commands.check_file_sizes.check_file_sizes")
    @patch("mcp_coder.cli.commands.check_file_sizes.load_allowlist")
    def test_uses_current_directory_when_project_dir_not_specified(
        self, mock_load: MagicMock, mock_check: MagicMock
    ) -> None:
        """Test that current directory is used when project_dir is None."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        mock_load.return_value = set()
        mock_check.return_value = _passing_result()

        result = execute_check_file_sizes(_args(None))

        assert result == 0
        call_args = mock_check.call_args
        # First positional argument should be the resolved cwd
        assert call_args[0][0] == Path.cwd().resolve()

    @patch("mcp_coder.cli.commands.check_file_sizes.check_file_sizes")
    @patch("mcp_coder.cli.commands.check_file_sizes.load_allowlist")
    def test_passes_max_lines_to_check(
        self, mock_load: MagicMock, mock_check: MagicMock, tmp_path: Path
    ) -> None:
        """Test that max_lines argument is passed to check_file_sizes."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        mock_load.return_value = set()
        mock_check.return_value = _passing_result()

        execute_check_file_sizes(_args(tmp_path, max_lines=1000))

        call_args = mock_check.call_args
        assert call_args[0][1] == 1000  # Second positional argument is max_lines

    @patch("mcp_coder.cli.commands.check_file_sizes.check_file_sizes")
    @patch("mcp_coder.cli.commands.check_file_sizes.load_allowlist")
    def test_max_lines_none_defaults_to_600(
        self, mock_load: MagicMock, mock_check: MagicMock, tmp_path: Path
    ) -> None:
        """Without --max-lines the check runs with the 600-line default."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        mock_load.return_value = set()
        mock_check.return_value = _passing_result()

        execute_check_file_sizes(_args(tmp_path, max_lines=None))

        assert mock_check.call_args[0][1] == 600

    @patch("mcp_coder.cli.commands.check_file_sizes.check_file_sizes")
    @patch("mcp_coder.cli.commands.check_file_sizes.load_allowlist")
    def test_loads_allowlist_from_project_dir(
        self, mock_load: MagicMock, mock_check: MagicMock, tmp_path: Path
    ) -> None:
        """Test that allowlist is loaded from project directory."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        allowlist = {"src/allowed_big.py"}
        mock_load.return_value = allowlist
        mock_check.return_value = _passing_result(allowlisted_count=1)

        execute_check_file_sizes(_args(tmp_path))

        expected_path = tmp_path / ".large-files-allowlist"
        mock_load.assert_called_once_with(expected_path)

        call_args = mock_check.call_args
        assert call_args[0][2] == allowlist  # Third positional argument is allowlist


class TestCheckFileSizesIntegration:
    """Integration tests for check file-size via CLI parser."""

    @patch("mcp_coder.cli.commands.check_file_sizes.execute_check_file_sizes")
    @patch("sys.argv", ["mcp-coder", "check", "file-size"])
    def test_command_routing(self, mock_execute: MagicMock) -> None:
        """Test that check file-size routes to correct handler."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0

        result = main()

        assert result == 0
        mock_execute.assert_called_once()

        call_args = mock_execute.call_args[0][0]  # First positional argument (args)
        assert isinstance(call_args, argparse.Namespace)

    @patch("mcp_coder.cli.commands.check_file_sizes.execute_check_file_sizes")
    @patch("sys.argv", ["mcp-coder", "check", "file-size", "--max-lines", "1000"])
    def test_max_lines_argument_parsing(self, mock_execute: MagicMock) -> None:
        """Test that --max-lines argument is parsed correctly."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0

        main()

        call_args = mock_execute.call_args[0][0]
        assert call_args.max_lines == 1000

    @patch("mcp_coder.cli.commands.check_file_sizes.execute_check_file_sizes")
    @patch(
        "sys.argv",
        ["mcp-coder", "check", "file-size", "--allowlist-file", "my-allowlist.txt"],
    )
    def test_allowlist_file_argument_parsing(self, mock_execute: MagicMock) -> None:
        """Test that --allowlist-file argument is parsed correctly."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0

        main()

        call_args = mock_execute.call_args[0][0]
        assert call_args.allowlist_file == "my-allowlist.txt"

    @patch("mcp_coder.cli.commands.check_file_sizes.execute_check_file_sizes")
    @patch(
        "sys.argv",
        ["mcp-coder", "check", "file-size", "--project-dir", "/some/path"],
    )
    def test_project_dir_argument_parsing(self, mock_execute: MagicMock) -> None:
        """Test that --project-dir argument is parsed correctly."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0

        main()

        call_args = mock_execute.call_args[0][0]
        assert call_args.project_dir == "/some/path"

    @patch("mcp_coder.cli.commands.check_file_sizes.execute_check_file_sizes")
    @patch("sys.argv", ["mcp-coder", "check", "file-size", "--show-allowlisted"])
    def test_show_allowlisted_argument_parsing(self, mock_execute: MagicMock) -> None:
        """Test that --show-allowlisted is parsed as a flag."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0

        main()

        call_args = mock_execute.call_args[0][0]
        assert call_args.show_allowlisted is True

    @patch("mcp_coder.cli.commands.check_file_sizes.execute_check_file_sizes")
    @patch("sys.argv", ["mcp-coder", "check", "file-size"])
    def test_default_argument_values(self, mock_execute: MagicMock) -> None:
        """Test that default argument values are set correctly."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0

        main()

        call_args = mock_execute.call_args[0][0]
        assert call_args.max_lines is None
        assert call_args.show_allowlisted is False
        assert call_args.update_allowlist is False
        assert call_args.allowlist_file == ".large-files-allowlist"
        assert call_args.project_dir is None

    @patch("mcp_coder.cli.commands.check_file_sizes.execute_check_file_sizes")
    @patch(
        "sys.argv",
        ["mcp-coder", "check", "file-size", "--update-allowlist", "--max-lines", "750"],
    )
    def test_update_allowlist_argument_parsing(self, mock_execute: MagicMock) -> None:
        """Test that --update-allowlist is parsed as a flag."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0

        main()

        call_args = mock_execute.call_args[0][0]
        assert call_args.update_allowlist is True
        assert call_args.max_lines == 750

    @patch(
        "sys.argv",
        [
            "mcp-coder",
            "check",
            "file-size",
            "--update-allowlist",
            "--show-allowlisted",
        ],
    )
    def test_update_and_show_are_mutually_exclusive(self) -> None:
        """--update-allowlist and --show-allowlisted cannot be combined."""
        from mcp_coder.cli.main import main

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 2


class TestCheckFileSizesEndToEnd:
    """End-to-end integration tests without mocking core logic.

    These tests create actual files and run the full command flow.
    """

    def test_passes_when_all_files_under_limit(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that command passes when all files are under the line limit."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "small.py").write_text("# Small file\n" * 50)

        result = execute_check_file_sizes(_args(tmp_path))

        assert result == 0
        captured = capsys.readouterr()
        assert "PASSED" in captured.out or "passed" in captured.out.lower()

    def test_fails_when_file_exceeds_limit(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that command fails when a file exceeds the line limit."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "large.py").write_text("# Line\n" * 150)

        result = execute_check_file_sizes(_args(tmp_path, max_lines=100))

        assert result == 1
        captured = capsys.readouterr()
        assert "large.py" in captured.out

    def test_allowlist_skips_specified_files(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that allowlisted files are skipped from violation reporting."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "large.py").write_text("# Line\n" * 150)
        (tmp_path / ".large-files-allowlist").write_text("src/large.py\n")

        result = execute_check_file_sizes(_args(tmp_path, max_lines=100))

        assert result == 0  # Should pass because the large file is allowlisted
        captured = capsys.readouterr()
        assert "allowlist" in captured.out.lower() or "PASSED" in captured.out

    def test_custom_max_lines_threshold(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that custom --max-lines threshold is respected."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "medium.py").write_text("# Line\n" * 75)

        assert execute_check_file_sizes(_args(tmp_path, max_lines=100)) == 0
        assert execute_check_file_sizes(_args(tmp_path, max_lines=50)) == 1

    def test_custom_allowlist_filename(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that custom --allowlist-file is used."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "large.py").write_text("# Line\n" * 150)
        (tmp_path / "my-custom-allowlist.txt").write_text("src/large.py\n")

        args = _args(tmp_path, max_lines=100, allowlist_file="my-custom-allowlist.txt")

        assert execute_check_file_sizes(args) == 0

    def test_empty_project_passes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that an empty project (no Python files) passes."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        (tmp_path / "src").mkdir()

        assert execute_check_file_sizes(_args(tmp_path)) == 0

    def test_multiple_directories_scanned(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that files in src/ and tests/ are both scanned."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "module.py").write_text("# Small\n" * 10)

        tests_dir = tmp_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_large.py").write_text("# Line\n" * 150)

        result = execute_check_file_sizes(_args(tmp_path, max_lines=100))

        assert result == 1  # Should fail due to large test file
        captured = capsys.readouterr()
        assert "test_large.py" in captured.out

    def test_stale_allowlist_entries_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that stale allowlist entries are reported in output."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "small.py").write_text("# Small\n" * 10)
        (tmp_path / ".large-files-allowlist").write_text("src/nonexistent.py\n")

        result = execute_check_file_sizes(_args(tmp_path, max_lines=100))

        assert result == 0
        captured = capsys.readouterr()
        assert "stale" in captured.out.lower() or "nonexistent" in captured.out

    def test_output_format_shows_line_counts(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that output includes line counts for violations."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "large.py").write_text("# Line\n" * 150)

        result = execute_check_file_sizes(_args(tmp_path, max_lines=100))

        assert result == 1
        captured = capsys.readouterr()
        assert "150" in captured.out

    def test_pass_output_uses_upstream_wording(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The pass report is rendered by the shared upstream implementation."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "small.py").write_text("# Small file\n" * 50)

        result = execute_check_file_sizes(_args(tmp_path))

        assert result == 0
        out = capsys.readouterr().out
        assert "File size check passed: all" in out
        assert "within 600 lines" in out

    def test_stale_entries_reported_on_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Stale allowlist entries are listed alongside violations."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "large.py").write_text("# Line\n" * 150)
        (tmp_path / ".large-files-allowlist").write_text("src/gone.py\n")

        result = execute_check_file_sizes(_args(tmp_path, max_lines=100))

        assert result == 1
        out = capsys.readouterr().out
        assert "src/large.py: 150 lines" in out
        assert "Stale allowlist entries (1):" in out
        assert "src/gone.py" in out


class TestShowAllowlisted:
    """--show-allowlisted lists every allowlist entry and always exits 0."""

    @staticmethod
    def _setup(project_dir: Path) -> None:
        src_dir = project_dir / "src"
        src_dir.mkdir()
        (src_dir / "large.py").write_text("# Line\n" * 150)
        (src_dir / "small.py").write_text("# Line\n" * 10)
        (project_dir / ".large-files-allowlist").write_text(
            "src/large.py\nsrc/small.py\nsrc/missing.py\n"
        )

    def test_lists_entries_with_sizes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Every entry is listed with its line count; removable ones are marked."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        self._setup(tmp_path)

        result = execute_check_file_sizes(
            _args(tmp_path, max_lines=100, show_allowlisted=True)
        )

        assert result == 0
        out = capsys.readouterr().out
        assert "Allowlisted files (3), limit 100:" in out
        assert "150 lines" in out
        assert "can be removed" in out

    def test_default_limit_is_600(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Without --max-lines the listing uses the 600-line default."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        self._setup(tmp_path)

        result = execute_check_file_sizes(
            _args(tmp_path, max_lines=None, show_allowlisted=True)
        )

        assert result == 0
        assert "Allowlisted files (3), limit 600:" in capsys.readouterr().out


class TestUnreadableAllowlist:
    """An allowlist that exists but cannot be read exits 2 with a message."""

    @pytest.mark.parametrize("kind", ["utf16", "directory", "permission"])
    def test_exits_2_naming_the_file(
        self,
        kind: str,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A UTF-16 file, a directory or a permission error exits 2."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        allowlist = tmp_path / ".large-files-allowlist"
        if kind == "utf16":
            allowlist.write_text("src/a.py\n", encoding="utf-16")
            result = execute_check_file_sizes(_args(tmp_path))
        elif kind == "directory":
            allowlist.mkdir()
            result = execute_check_file_sizes(_args(tmp_path))
        else:
            allowlist.write_text("src/a.py\n")
            with patch.object(
                Path, "read_bytes", side_effect=PermissionError("denied")
            ):
                result = execute_check_file_sizes(_args(tmp_path))

        assert result == 2
        captured = capsys.readouterr()
        assert str(allowlist) in captured.err
        assert captured.out == ""

    def test_show_mode_exits_2_on_utf16(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Show mode reads the allowlist the same way and exits 2."""
        from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

        allowlist = tmp_path / ".large-files-allowlist"
        allowlist.write_text("src/a.py\n", encoding="utf-16")

        result = execute_check_file_sizes(_args(tmp_path, show_allowlisted=True))

        assert result == 2
        assert str(allowlist) in capsys.readouterr().err
