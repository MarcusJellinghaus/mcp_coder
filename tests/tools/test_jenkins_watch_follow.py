"""Unit tests for tools/jenkins_watch_follow.py (sleep injected, real files)."""

from __future__ import annotations

import importlib
from collections.abc import Callable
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

    assert (
        jenkins_watch_follow.main([str(file)], sleep=_stop, parent_alive=lambda: True)
        == 0
    )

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
        jenkins_watch_follow.main([str(file)], sleep=_stop, parent_alive=lambda: True)
    assert capsys.readouterr().out == "[10:00:00] one\n[10:00:01] two\n"

    with file.open("ab") as stream:
        stream.write(b"ee\n[10:00:03] RESULT: idle\n")

    assert (
        jenkins_watch_follow.main([str(file)], sleep=_stop, parent_alive=lambda: True)
        == 0
    )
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

    assert (
        jenkins_watch_follow.main([str(file)], sleep=sleep, parent_alive=lambda: True)
        == 0
    )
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

    assert (
        jenkins_watch_follow.main([str(file)], sleep=sleep, parent_alive=lambda: True)
        == 1
    )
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

    assert (
        jenkins_watch_follow.main([str(file)], sleep=_stop, parent_alive=lambda: True)
        == 1
    )
    assert not _cursor_file(file).exists()


def _counting_sleep(
    calls: list[float], on_call: dict[int, Callable[[], None]] | None = None
) -> Callable[[float], None]:
    """Return a sleep that records each call, runs ``on_call[n]`` and stops after 10."""

    def sleep(seconds: float) -> None:
        calls.append(seconds)
        if on_call and len(calls) in on_call:
            on_call[len(calls)]()
        if len(calls) >= 10:
            raise Stop

    return sleep


def _append(file: Path, data: bytes) -> Callable[[], None]:
    def write() -> None:
        with file.open("ab") as stream:
            stream.write(data)

    return write


def _set_three_poll_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        jenkins_watch_follow,
        "IDLE_LIMIT_SECONDS",
        3 * jenkins_watch_follow.POLL_SECONDS,
    )


def test_parent_gone_returns_3_before_reading(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] #12 running\n")

    assert (
        jenkins_watch_follow.main([str(file)], sleep=_stop, parent_alive=lambda: False)
        == 3
    )
    assert capsys.readouterr().out == ""
    assert not _cursor_file(file).exists()


def test_parent_gone_mid_run_stops_before_new_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] one\n")
    calls: list[float] = []
    polls: list[None] = []

    def parent_alive() -> bool:
        polls.append(None)
        return len(polls) == 1

    sleep = _counting_sleep(calls, {1: _append(file, b"[10:00:01] two\n")})

    assert (
        jenkins_watch_follow.main([str(file)], sleep=sleep, parent_alive=parent_alive)
        == 3
    )
    assert len(calls) == 1
    assert capsys.readouterr().out == "[10:00:00] one\n"
    assert int(_cursor_file(file).read_text(encoding="ascii")) == len(
        b"[10:00:00] one\n"
    )


def test_idle_limit_returns_3(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_three_poll_limit(monkeypatch)
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] #12 running\n")
    calls: list[float] = []

    assert (
        jenkins_watch_follow.main(
            [str(file)], sleep=_counting_sleep(calls), parent_alive=lambda: True
        )
        == 3
    )
    assert len(calls) == 3
    assert capsys.readouterr().out == "[10:00:00] #12 running\n"


def test_new_bytes_reset_idle_count(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_three_poll_limit(monkeypatch)
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] #12 running\n")
    calls: list[float] = []
    sleep = _counting_sleep(calls, {2: _append(file, b"[10:00:01] two\n")})

    assert (
        jenkins_watch_follow.main([str(file)], sleep=sleep, parent_alive=lambda: True)
        == 3
    )
    assert len(calls) == 5
    assert capsys.readouterr().out == "[10:00:00] #12 running\n[10:00:01] two\n"


def test_missing_file_at_cursor_0_returns_3_via_idle_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_three_poll_limit(monkeypatch)
    file = tmp_path / "watch_1.out"
    calls: list[float] = []

    assert (
        jenkins_watch_follow.main(
            [str(file)], sleep=_counting_sleep(calls), parent_alive=lambda: True
        )
        == 3
    )
    assert len(calls) == 2
    assert not _cursor_file(file).exists()


def test_default_parent_alive_is_true_while_parent_runs() -> None:
    assert jenkins_watch_follow.make_parent_alive()() is True
