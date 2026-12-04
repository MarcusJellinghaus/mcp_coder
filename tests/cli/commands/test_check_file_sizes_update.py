"""Tests for ``mcp-coder check file-size --update-allowlist``."""

import argparse
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.cli.commands.check_file_sizes import execute_check_file_sizes

ALLOWLIST = ".large-files-allowlist"


def _big(path: Path) -> None:
    """Write a 150-line file, over the 100-line test limit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Line\n" * 150, encoding="utf-8")


def _small(path: Path) -> None:
    """Write a 10-line file, under the 100-line test limit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Line\n" * 10, encoding="utf-8")


def _run(project_dir: Path, **overrides: object) -> int:
    """Run update mode with a 100-line limit and per-test overrides."""
    values: dict[str, object] = {
        "project_dir": str(project_dir),
        "max_lines": 100,
        "allowlist_file": ALLOWLIST,
        "show_allowlisted": False,
        "update_allowlist": True,
    }
    values.update(overrides)
    return execute_check_file_sizes(argparse.Namespace(**values))


def _write_allowlist(project_dir: Path, content: bytes) -> Path:
    path = project_dir / ALLOWLIST
    path.write_bytes(content)
    return path


class TestUpdateAllowlistRewrite:
    """The allowlist is rewritten as header + sorted entries."""

    def test_keeps_header_sorts_and_removes_under_limit(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Header comments and blank lines are kept verbatim; entries sorted."""
        _big(tmp_path / "src" / "a.py")
        _big(tmp_path / "src" / "b.py")
        _small(tmp_path / "src" / "small.py")
        path = _write_allowlist(
            tmp_path,
            b"# my header\n# second line\n\nsrc/b.py\nsrc/a.py\nsrc/small.py\n",
        )

        result = _run(tmp_path)

        assert result == 0
        assert path.read_bytes() == (
            b"# my header\n# second line\n\nsrc/a.py\nsrc/b.py\n"
        )
        captured = capsys.readouterr()
        assert "  - src/small.py" in captured.out
        assert "+ " not in captured.out
        assert captured.err == ""

    def test_bom_is_removed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A UTF-8 BOM is dropped; the first line stays a comment."""
        _big(tmp_path / "src" / "big.py")
        path = _write_allowlist(tmp_path, b"\xef\xbb\xbf# header\nsrc/big.py\n")

        result = _run(tmp_path)

        assert result == 0
        assert path.read_bytes() == b"# header\nsrc/big.py\n"
        captured = capsys.readouterr()
        assert "reformatted" in captured.out
        assert captured.err == ""

    @pytest.mark.parametrize(
        "entry",
        ["src/gone.py", "./src/big.py", "src/dir", "src/small.py", "../outside.py"],
        ids=["missing", "dot-prefix", "directory", "under-limit", "outside"],
    )
    def test_drops_entry(
        self, entry: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Entries that are missing, non-canonical or under the limit are dropped."""
        project = tmp_path / "proj"
        _big(project / "src" / "big.py")
        _small(project / "src" / "small.py")
        (project / "src" / "dir").mkdir()
        _big(tmp_path / "outside.py")
        path = _write_allowlist(project, f"# header\n{entry}\n".encode())

        result = _run(project)

        assert result == 0
        assert path.read_text(encoding="utf-8") == "# header\nsrc/big.py\n"
        captured = capsys.readouterr()
        assert f"  - {entry}" in captured.out
        assert "  + src/big.py" in captured.out
        assert captured.err == ""

    def test_keeps_gitignored_entry(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A gitignored file the scan cannot see stays allowlisted."""
        (tmp_path / ".gitignore").write_text("vendor/\n", encoding="utf-8")
        _big(tmp_path / "vendor" / "lib.py")
        _big(tmp_path / "src" / "big.py")
        path = _write_allowlist(tmp_path, b"vendor/lib.py\n")

        result = _run(tmp_path)

        assert result == 0
        assert path.read_text(encoding="utf-8") == "src/big.py\nvendor/lib.py\n"
        captured = capsys.readouterr()
        assert "  + src/big.py" in captured.out
        assert "vendor/lib.py" not in captured.out
        assert captured.err == ""

    def test_keeps_unreadable_entry(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A file that is not UTF-8 cannot be counted and stays allowlisted."""
        blob = tmp_path / "src" / "blob.bin"
        blob.parent.mkdir()
        blob.write_bytes(b"\xff\xfe\x80 not utf-8\n" * 200)
        _big(tmp_path / "src" / "big.py")
        path = _write_allowlist(tmp_path, b"src/blob.bin\n")

        result = _run(tmp_path)

        assert result == 0
        assert path.read_text(encoding="utf-8") == "src/big.py\nsrc/blob.bin\n"
        captured = capsys.readouterr()
        assert "  + src/big.py" in captured.out
        assert "src/blob.bin" not in captured.out
        assert captured.err == ""

    def test_adds_new_violations_sorted(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """New over-limit files are added in sorted order and reported."""
        _big(tmp_path / "src" / "b.py")
        _big(tmp_path / "src" / "a.py")
        path = _write_allowlist(tmp_path, b"# header\n")

        result = _run(tmp_path)

        assert result == 0
        assert path.read_text(encoding="utf-8") == "# header\nsrc/a.py\nsrc/b.py\n"
        captured = capsys.readouterr()
        assert "  + src/a.py\n  + src/b.py" in captured.out
        assert captured.err == ""

    def test_reformat_only(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Unsorted and duplicated entries are rewritten sorted and unique."""
        _big(tmp_path / "src" / "a.py")
        _big(tmp_path / "src" / "b.py")
        path = _write_allowlist(tmp_path, b"# header\nsrc/b.py\nsrc/a.py\nsrc/a.py\n")

        result = _run(tmp_path)

        assert result == 0
        assert path.read_text(encoding="utf-8") == "# header\nsrc/a.py\nsrc/b.py\n"
        captured = capsys.readouterr()
        assert "reformatted" in captured.out
        assert captured.err == ""

    def test_up_to_date_leaves_file_untouched(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A correct allowlist is not written at all."""
        _big(tmp_path / "src" / "a.py")
        path = _write_allowlist(tmp_path, b"# header\n\nsrc/a.py\n")
        before = path.stat().st_mtime_ns

        result = _run(tmp_path)

        assert result == 0
        assert path.read_bytes() == b"# header\n\nsrc/a.py\n"
        assert path.stat().st_mtime_ns == before
        captured = capsys.readouterr()
        assert "up to date" in captured.out
        assert captured.err == ""

    def test_crlf_is_kept(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A CRLF allowlist stays CRLF after a rewrite."""
        _big(tmp_path / "src" / "a.py")
        _big(tmp_path / "src" / "b.py")
        path = _write_allowlist(tmp_path, b"# header\r\nsrc/b.py\r\nsrc/a.py\r\n")

        result = _run(tmp_path)

        assert result == 0
        assert path.read_bytes() == b"# header\r\nsrc/a.py\r\nsrc/b.py\r\n"
        assert "reformatted" in capsys.readouterr().out


class TestUpdateAllowlistMissingFile:
    """Behaviour when the allowlist does not exist yet."""

    def test_created_with_default_header(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Violations create the file with a header naming the update command."""
        _big(tmp_path / "src" / "a.py")

        result = _run(tmp_path)

        assert result == 0
        text = (tmp_path / ALLOWLIST).read_text(encoding="utf-8")
        header = [line for line in text.splitlines() if line.startswith("#")]
        assert any("--update-allowlist" in line for line in header)
        assert text.endswith("\nsrc/a.py\n")
        captured = capsys.readouterr()
        assert "  + src/a.py" in captured.out
        assert captured.err == ""

    def test_not_created_without_violations(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Without violations no allowlist file is created."""
        _small(tmp_path / "src" / "a.py")

        result = _run(tmp_path)

        assert result == 0
        assert not (tmp_path / ALLOWLIST).exists()
        captured = capsys.readouterr()
        assert "no allowlist is needed" in captured.out
        assert captured.err == ""


class TestUpdateAllowlistErrors:
    """Errors exit 2 and leave the allowlist untouched."""

    def test_requires_max_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Update mode refuses to guess the limit."""
        _big(tmp_path / "src" / "a.py")
        path = _write_allowlist(tmp_path, b"src/b.py\n")

        result = _run(tmp_path, max_lines=None)

        assert result == 2
        assert path.read_bytes() == b"src/b.py\n"
        captured = capsys.readouterr()
        assert "--max-lines" in captured.err
        assert captured.out == ""

    def test_allowlist_outside_project(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An allowlist path outside the project is refused before any write."""
        project = tmp_path / "proj"
        _big(project / "src" / "a.py")

        result = _run(project, allowlist_file="../outside.txt")

        assert result == 2
        assert not (tmp_path / "outside.txt").exists()
        captured = capsys.readouterr()
        assert "../outside.txt" in captured.err
        assert captured.out == ""

    def test_write_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A failing write exits 2 with a message."""
        _big(tmp_path / "src" / "a.py")

        with patch(
            "mcp_coder.cli.commands.check_file_sizes.write_repo_text",
            side_effect=OSError("disk"),
        ):
            result = _run(tmp_path)

        assert result == 2
        assert not (tmp_path / ALLOWLIST).exists()
        captured = capsys.readouterr()
        assert "disk" in captured.err
        assert ALLOWLIST in captured.err


class TestUpdateAllowlistSpecialPaths:
    """Paths the allowlist format cannot express, or spells differently."""

    def test_hash_in_path_is_warned_and_skipped(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A path containing '#' cannot be allowlisted and is not written."""
        _big(tmp_path / "src" / "a#b.py")
        path = _write_allowlist(tmp_path, b"# header\n")

        result = _run(tmp_path)

        assert result == 0
        assert path.read_bytes() == b"# header\n"
        captured = capsys.readouterr()
        assert "src/a#b.py" in captured.err

        assert _run(tmp_path) == 0
        assert path.read_bytes() == b"# header\n"
        assert "up to date" in capsys.readouterr().out

    @pytest.mark.skipif(sys.platform != "win32", reason="case-insensitive paths")
    def test_wrong_case_is_replaced(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An entry spelled in the wrong case is replaced by the disk spelling."""
        _big(tmp_path / "src" / "big.py")
        path = _write_allowlist(tmp_path, b"SRC/big.py\n")

        result = _run(tmp_path)

        assert result == 0
        assert path.read_text(encoding="utf-8") == "src/big.py\n"
        captured = capsys.readouterr()
        assert "  - SRC/big.py" in captured.out
        assert "  + src/big.py" in captured.out
