"""Unit tests for tools/jenkins_watch_follow.py (sleep injected, real files)."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

jenkins_watch_follow = importlib.import_module("jenkins_watch_follow")


class Stop(Exception):
    """Raised by a test's sleep to end a run that would otherwise poll forever."""


def _stop(_seconds: float) -> None:
    raise Stop


def _cursor_file(file: Path) -> Path:
    return file.with_name(file.name + ".cursor")


def test_prints_only_event_lines_and_exits_after_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(
        b"[10:00:00] #12 running\r\n"
        + "  label: a → b\r\n".encode()
        + b"      12: ERROR x\r\n"
        + b"  log download failed: x\r\n"
        + b"[10:00:01] bad \xff\r\n"
        + b"[10:00:02] RESULT: idle\r\n"
    )

    assert jenkins_watch_follow.main([str(file)], sleep=_stop) == 0

    out = capsys.readouterr().out
    assert out == (
        "[10:00:00] #12 running\n"
        "  label: a → b\n"
        "[10:00:01] bad �\n"
        "[10:00:02] RESULT: idle\n"
    )
    assert "\r" not in out


def test_cursor_resumes_without_skipping_or_repeating(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] one\n[10:00:01] two\n[10:00:02] thr")

    with pytest.raises(Stop):
        jenkins_watch_follow.main([str(file)], sleep=_stop)
    assert capsys.readouterr().out == "[10:00:00] one\n[10:00:01] two\n"

    with file.open("ab") as stream:
        stream.write(b"ee\n[10:00:03] RESULT: idle\n")

    assert jenkins_watch_follow.main([str(file)], sleep=_stop) == 0
    assert capsys.readouterr().out == "[10:00:02] three\n[10:00:03] RESULT: idle\n"
    assert int(_cursor_file(file).read_text(encoding="ascii")) == file.stat().st_size


def test_waits_for_missing_file_and_exits_only_after_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "watch_1.out"
    calls: list[float] = []

    def sleep(seconds: float) -> None:
        calls.append(seconds)
        if len(calls) == 2:
            file.write_bytes(b"[10:00:00] #12 running\n")
        elif len(calls) == 3:
            with file.open("ab") as stream:
                stream.write(b"[10:00:05] RESULT: problem\n")
        elif len(calls) > 3:
            raise Stop

    assert jenkins_watch_follow.main([str(file)], sleep=sleep) == 0
    assert len(calls) == 3
    assert capsys.readouterr().out == (
        "[10:00:00] #12 running\n[10:00:05] RESULT: problem\n"
    )


def test_file_gone_after_reading_returns_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] #12 running\n")
    calls: list[float] = []

    def sleep(seconds: float) -> None:
        calls.append(seconds)
        if len(calls) == 1:
            file.unlink()
        else:
            raise Stop

    assert jenkins_watch_follow.main([str(file)], sleep=sleep) == 1
    captured = capsys.readouterr()
    assert captured.out == "[10:00:00] #12 running\n"
    assert str(file) in captured.err


class _BrokenStdout:
    def write(self, _text: str) -> int:
        raise OSError("stdout closed")

    def flush(self) -> None:
        raise OSError("stdout closed")


def test_stdout_error_returns_1_without_saving_cursor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] #12 running\n")
    monkeypatch.setattr("sys.stdout", _BrokenStdout())

    assert jenkins_watch_follow.main([str(file)], sleep=_stop) == 1
    assert not _cursor_file(file).exists()
