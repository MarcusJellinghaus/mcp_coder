"""Tests for mcp_coder.utils.tee_output."""

import sys
from pathlib import Path

import pytest

from mcp_coder.utils.tee_output import tee_output


def test_tee_output_creates_parents_and_copies_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "a" / "b" / "watch.log"
    with tee_output(output):
        print("one")
        print("two")
    assert output.read_text(encoding="utf-8") == "one\ntwo\n"
    assert capsys.readouterr().out == "one\ntwo\n"


def test_tee_output_restores_stdout(tmp_path: Path) -> None:
    stdout = sys.stdout
    with tee_output(tmp_path / "out.log"):
        assert sys.stdout is not stdout
    assert sys.stdout is stdout


def test_tee_output_restores_stdout_after_exception(tmp_path: Path) -> None:
    stdout = sys.stdout
    output = tmp_path / "out.log"
    with pytest.raises(RuntimeError):
        with tee_output(output):
            print("before")
            raise RuntimeError("boom")
    assert sys.stdout is stdout
    assert output.read_text(encoding="utf-8") == "before\n"


def test_tee_output_existing_file_raises_and_is_unchanged(tmp_path: Path) -> None:
    output = tmp_path / "out.log"
    output.write_text("old\n", encoding="utf-8")
    stdout = sys.stdout
    with pytest.raises(FileExistsError):
        with tee_output(output):
            print("new")
    assert sys.stdout is stdout
    assert output.read_text(encoding="utf-8") == "old\n"
