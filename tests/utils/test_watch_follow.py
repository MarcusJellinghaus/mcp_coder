"""Unit tests for ``mcp_coder.utils.watch_follow`` (sleep injected, real files)."""

from __future__ import annotations

import os
import sys
import textwrap
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.utils import watch_follow
from mcp_coder.utils.subprocess_runner import CommandOptions, execute_subprocess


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

    assert watch_follow.follow(file, sleep=_stop, parent_alive=lambda: True) == 0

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
        watch_follow.follow(file, sleep=_stop, parent_alive=lambda: True)
    assert capsys.readouterr().out == "[10:00:00] one\n[10:00:01] two\n"

    with file.open("ab") as stream:
        stream.write(b"ee\n[10:00:03] RESULT: idle\n")

    assert watch_follow.follow(file, sleep=_stop, parent_alive=lambda: True) == 0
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

    assert watch_follow.follow(file, sleep=sleep, parent_alive=lambda: True) == 0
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

    assert watch_follow.follow(file, sleep=sleep, parent_alive=lambda: True) == 1
    captured = capsys.readouterr()
    assert captured.out == "[10:00:00] #12 running\n"
    assert str(file) in captured.err


class _BrokenStdout:
    """A stdout whose ``write`` fails once ``ok_writes`` calls have succeeded."""

    def __init__(self, ok_writes: int = 0) -> None:
        self.ok_writes = ok_writes
        self.writes = 0

    def write(self, text: str) -> int:
        self.writes += 1
        if self.writes > self.ok_writes:
            raise OSError("stdout closed")
        return len(text)

    def flush(self) -> None:
        pass


def test_stdout_error_returns_1_without_saving_cursor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] #12 running\n")
    monkeypatch.setattr("sys.stdout", _BrokenStdout())

    assert watch_follow.follow(file, sleep=_stop, parent_alive=lambda: True) == 1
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
        watch_follow, "IDLE_LIMIT_SECONDS", 3 * watch_follow.POLL_SECONDS
    )


def test_parent_gone_returns_3_before_reading(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] #12 running\n")

    assert watch_follow.follow(file, sleep=_stop, parent_alive=lambda: False) == 3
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

    assert watch_follow.follow(file, sleep=sleep, parent_alive=parent_alive) == 3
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
        watch_follow.follow(
            file, sleep=_counting_sleep(calls), parent_alive=lambda: True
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

    assert watch_follow.follow(file, sleep=sleep, parent_alive=lambda: True) == 3
    assert len(calls) == 5
    assert capsys.readouterr().out == "[10:00:00] #12 running\n[10:00:01] two\n"


_HIDDEN = [
    "[10:00:00] still watching",
    "[10:00:01] running  #1  mcp_coder - #43 - implement - #1",
    "[10:00:02] 43 label: status-06:implementing",
    "[10:00:03] label: none",
    "  label: status-06:implementing → status-07:code-review",
    "[10:00:04] 43 waiting: nothing running or queued; waiting since 10:00",
    "[10:00:05] still running  #1  mcp_coder - #43 - implement - #1",
]
_SHOWN = [
    "[10:00:06] watching 43; 0 builds known",
    "[10:00:07] failure  #2  mcp_coder - #43 - implement - #2",
    "[10:00:08] 43 next: /implementation_review",
    "[10:00:09] 43 PR created",
    "[10:00:10] note: x",
    "[10:00:11] Jenkins error: x",
    "[10:00:12] jenkins-down: x",
    "[10:00:13] jenkins-back",
    "[10:00:14] GitHub check failed: x",
    "[10:00:15] GitHub check works again",
    "[10:00:16] EVENT: waiting 43 status-08:ready-pr (nothing running or queued)",
    "[10:00:17] EVENT: heartbeat 43",
    "[10:00:18] Jenkins build list is old: listed 09:55:00",
    "[10:00:19] Jenkins build list is fresh again: listed 10:00:19",
    "[10:00:20] RESULT: done 40",
]


def test_important_only_hides_noise_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_text("\n".join(_HIDDEN + _SHOWN) + "\n", encoding="utf-8")

    assert (
        watch_follow.follow(
            file, sleep=_stop, parent_alive=lambda: True, important_only=True
        )
        == 0
    )
    assert capsys.readouterr().out == "\n".join(_SHOWN) + "\n"


def test_hidden_lines_reset_idle_count(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_three_poll_limit(monkeypatch)
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"")
    calls: list[float] = []

    def sleep(seconds: float) -> None:
        calls.append(seconds)
        if len(calls) <= 6:
            _append(file, b"[10:00:00] still watching\n")()
        elif len(calls) == 7:
            _append(file, b"[10:00:01] RESULT: idle\n")()
        else:
            raise Stop

    assert (
        watch_follow.follow(
            file, sleep=sleep, parent_alive=lambda: True, important_only=True
        )
        == 0
    )
    assert len(calls) == 7
    assert capsys.readouterr().out == "[10:00:01] RESULT: idle\n"


def test_missing_file_at_cursor_0_returns_3_via_idle_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_three_poll_limit(monkeypatch)
    file = tmp_path / "watch_1.out"
    calls: list[float] = []

    assert (
        watch_follow.follow(
            file, sleep=_counting_sleep(calls), parent_alive=lambda: True
        )
        == 3
    )
    assert len(calls) == 2
    assert not _cursor_file(file).exists()


def _flaky_replace(
    monkeypatch: pytest.MonkeyPatch, calls: list[None], failures: int
) -> None:
    """Make ``os.replace`` raise ``PermissionError`` on its first ``failures`` calls."""
    real_replace = os.replace

    def fake(src: Path, dst: Path) -> None:
        calls.append(None)
        if len(calls) <= failures:
            raise PermissionError("locked")
        real_replace(src, dst)

    monkeypatch.setattr(watch_follow, "_RETRY_DELAY", 0)
    monkeypatch.setattr(os, "replace", fake)


def test_save_cursor_retries_transient_permission_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cursor_file = _cursor_file(tmp_path / "watch_1.out")
    calls: list[None] = []
    _flaky_replace(monkeypatch, calls, failures=2)

    watch_follow.save_cursor(cursor_file, 42)

    assert cursor_file.read_text(encoding="ascii") == "42"
    assert len(calls) == 3


def test_save_cursor_raises_after_last_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cursor_file = _cursor_file(tmp_path / "watch_1.out")
    calls: list[None] = []
    _flaky_replace(monkeypatch, calls, failures=1_000)

    with pytest.raises(PermissionError):
        watch_follow.save_cursor(cursor_file, 42)
    assert len(calls) == watch_follow._RETRY_ATTEMPTS


def test_startup_read_retries_transient_permission_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] one\n[10:00:01] RESULT: idle\n")
    cursor_file = _cursor_file(file)
    cursor_file.write_text(str(len(b"[10:00:00] one\n")), encoding="ascii")
    real_read_text = Path.read_text
    failed: list[None] = []

    def fake(self: Path, *args: Any, **kwargs: Any) -> str:
        if self == cursor_file and not failed:
            failed.append(None)
            raise PermissionError("locked")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(watch_follow, "_RETRY_DELAY", 0)
    monkeypatch.setattr(Path, "read_text", fake)

    assert watch_follow.follow(file, sleep=_stop, parent_alive=lambda: True) == 0
    assert failed
    assert capsys.readouterr().out == "[10:00:01] RESULT: idle\n"


def test_persistent_save_failure_warns_once_and_keeps_following(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] one\n")
    _flaky_replace(monkeypatch, [], failures=1_000)
    calls: list[float] = []
    sleep = _counting_sleep(
        calls, {1: _append(file, b"[10:00:01] two\n[10:00:02] RESULT: idle\n")}
    )

    assert watch_follow.follow(file, sleep=sleep, parent_alive=lambda: True) == 0
    captured = capsys.readouterr()
    assert captured.out == ("[10:00:00] one\n[10:00:01] two\n[10:00:02] RESULT: idle\n")
    assert captured.err.count("\n") == 1
    assert not _cursor_file(file).exists()


def _count_saves(monkeypatch: pytest.MonkeyPatch, calls: list[int]) -> None:
    """Record each ``save_cursor`` call's cursor, then save as usual."""
    real_save = watch_follow.save_cursor

    def wrapper(cursor_file: Path, cursor: int) -> None:
        calls.append(cursor)
        real_save(cursor_file, cursor)

    monkeypatch.setattr(watch_follow, "save_cursor", wrapper)


def test_burst_ending_in_result_saves_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] one\n[10:00:01] two\n[10:00:02] RESULT: idle\n")
    saves: list[int] = []
    _count_saves(monkeypatch, saves)

    assert watch_follow.follow(file, sleep=_stop, parent_alive=lambda: True) == 0
    assert len(saves) == 1
    assert int(_cursor_file(file).read_text(encoding="ascii")) == file.stat().st_size


def test_burst_without_result_saves_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] one\n[10:00:01] two\n[10:00:02] three\n")
    saves: list[int] = []
    _count_saves(monkeypatch, saves)

    with pytest.raises(Stop):
        watch_follow.follow(file, sleep=_stop, parent_alive=lambda: True)
    assert len(saves) == 1
    assert int(_cursor_file(file).read_text(encoding="ascii")) == file.stat().st_size


def test_stdout_error_on_second_event_saves_cursor_before_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "watch_1.out"
    file.write_bytes(b"[10:00:00] one\n[10:00:01] two\n")
    monkeypatch.setattr("sys.stdout", _BrokenStdout(ok_writes=2))

    assert watch_follow.follow(file, sleep=_stop, parent_alive=lambda: True) == 1
    assert int(_cursor_file(file).read_text(encoding="ascii")) == len(
        b"[10:00:00] one\n"
    )


def test_default_parent_alive_is_true_while_parent_runs() -> None:
    assert watch_follow.make_parent_alive()() is True


# Runs make_parent_alive() in a grandchild: records the check while the
# intermediate process lives ("ready"), then waits for it to turn False.
# The module is loaded by file path: importing it by name would import
# mcp_coder, which costs seconds in the grandchild. The intermediate process
# is itself a python.exe, which the image-name walk would skip, so
# LAUNCHER_IMAGES is emptied; the walk is covered by the table tests below.
_FOLLOWER_SIDE = textwrap.dedent(
    """
    import importlib.util, os, pathlib, sys, time
    spec = importlib.util.spec_from_file_location("watch_follow", sys.argv[1])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.LAUNCHER_IMAGES = frozenset()
    work = pathlib.Path(sys.argv[2])
    check = mod.make_parent_alive()
    (work / "ready").write_text(str(check()))
    deadline = time.monotonic() + 30
    while check() and time.monotonic() < deadline:
        time.sleep(0.05)
    (work / "result.tmp").write_text(str(check()))
    os.replace(work / "result.tmp", work / "result")
    """
)

# Plays the wrapper: starts the follower side, exits once it is set up.
_INTERMEDIATE = textwrap.dedent(
    """
    import pathlib, subprocess, sys, time
    subprocess.Popen(
        [sys.executable, "-c", sys.argv[1], sys.argv[2], sys.argv[3]],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 30
    while not (pathlib.Path(sys.argv[3]) / "ready").exists():
        if time.monotonic() > deadline:
            sys.exit(1)
        time.sleep(0.05)
    """
)


def test_default_parent_alive_turns_false_when_parent_exits(tmp_path: Path) -> None:
    module_file = str(Path(watch_follow.__file__))
    run = execute_subprocess(
        [
            sys.executable,
            "-c",
            _INTERMEDIATE,
            _FOLLOWER_SIDE,
            module_file,
            str(tmp_path),
        ],
        CommandOptions(timeout_seconds=60),
    )
    assert not run.timed_out, "intermediate process timed out"
    assert run.return_code == 0, (
        f"intermediate process failed: {run.return_code} "
        f"{run.execution_error or ''} {run.stderr}"
    )
    result = tmp_path / "result"
    deadline = time.monotonic() + 60
    while not result.exists() and time.monotonic() < deadline:
        time.sleep(0.05)

    assert (tmp_path / "ready").read_text() == "True"
    assert result.read_text() == "False"


# pid -> (parent pid, image name)
_VENV_CHAIN = {
    30: (40, "mcp-coder.exe"),
    40: (50, "bash.exe"),
    50: (1, "claude.exe"),
}
_TOOL_ENV_CHAIN = {
    20: (30, "python.exe"),
    30: (40, "mcp-coder.exe"),
    40: (50, "bash.exe"),
}


@pytest.mark.parametrize(
    ("start", "table", "expected"),
    [
        pytest.param(30, _VENV_CHAIN, 40, id="venv-chain-after-venv-skip"),
        pytest.param(20, _TOOL_ENV_CHAIN, 40, id="tool-env-chain"),
        pytest.param(
            20,
            {20: (30, "Python.EXE"), 30: (40, "bash.exe")},
            30,
            id="case-insensitive",
        ),
        pytest.param(40, _VENV_CHAIN, 40, id="no-launcher-layer"),
        pytest.param(99, _VENV_CHAIN, 99, id="start-missing-from-table"),
        pytest.param(None, _VENV_CHAIN, None, id="start-none"),
        pytest.param(20, {20: (20, "python.exe")}, 20, id="cycle-terminates"),
    ],
)
def test_watched_ancestor(
    start: int | None,
    table: dict[int, tuple[int, str]],
    expected: int | None,
) -> None:
    assert watch_follow.watched_ancestor(start, table) == expected
