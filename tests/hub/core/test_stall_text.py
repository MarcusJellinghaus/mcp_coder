"""Tests for the stall-record text: idle check, condensed stacks, cap, parser."""

from __future__ import annotations

import queue
import sys
import threading
from collections.abc import Iterator
from types import CodeType, FrameType

import pytest

from mcp_coder.hub.core import diagnostics
from mcp_coder.hub.core.stall_text import (
    MAX_CPU_TEXT,
    MAX_STALL_TEXT,
    UI_AT_LOOP,
    UI_NAME,
    format_cpu,
    format_stacks,
    is_idle,
    stall_ms,
)
from mcp_coder.hub.core.workers import DaemonWorkers
from tests.hub.builders import wait_for_top_frame


def _hold(lock: threading.Lock) -> None:
    lock.acquire()  # pylint: disable=consider-using-with
    lock.release()


@pytest.fixture(name="threads")
def fixture_threads() -> Iterator[dict[str, threading.Thread]]:
    """Threads in Event.wait, Queue.get, an idle worker and a Lock.acquire.

    Each has reached its blocking call when the fixture yields.
    """
    stop = threading.Event()
    jobs: queue.Queue[None] = queue.Queue()
    lock = threading.Lock()
    lock.acquire()  # pylint: disable=consider-using-with
    workers = DaemonWorkers("hub-w", 1)
    started = {
        "hub-event": threading.Thread(target=stop.wait, name="hub-event", daemon=True),
        "hub-queue": threading.Thread(target=jobs.get, name="hub-queue", daemon=True),
        "hub-lock": threading.Thread(
            target=_hold, args=(lock,), name="hub-lock", daemon=True
        ),
    }
    for thread in started.values():
        thread.start()
    threads = dict(started)
    threads["hub-w-0"] = next(t for t in threading.enumerate() if t.name == "hub-w-0")
    try:
        condition_wait = threading.Condition.wait.__code__
        wait_for_top_frame(threads["hub-event"], condition_wait)
        wait_for_top_frame(threads["hub-queue"], condition_wait)
        wait_for_top_frame(
            threads["hub-w-0"],
            DaemonWorkers._loop.__code__,  # pylint: disable=protected-access
        )
        wait_for_top_frame(threads["hub-lock"], _hold.__code__)
        yield threads
    finally:
        stop.set()
        jobs.put(None)
        lock.release()
        workers.shutdown(timeout=2.0)
        for thread in started.values():
            thread.join(timeout=2.0)


def _frame_of(thread: threading.Thread) -> FrameType:
    assert thread.ident is not None
    # Private but documented; the only way to read another thread's stack.
    return sys._current_frames()[thread.ident]  # pylint: disable=protected-access


def _format_here(loop_code: CodeType | None) -> str:
    return format_stacks([(UI_NAME, sys._getframe())], loop_code=loop_code)


def _frame_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if not line.startswith("---")]


@pytest.mark.parametrize("name", ["hub-event", "hub-queue", "hub-w-0"])
def test_waiting_threads_are_idle_one_line(
    threads: dict[str, threading.Thread], name: str
) -> None:
    frame = _frame_of(threads[name])

    assert is_idle(frame)
    assert format_stacks([(name, frame)]) == f"--- {name} --- idle"


def test_thread_blocked_in_lock_acquire_keeps_its_stack(
    threads: dict[str, threading.Thread],
) -> None:
    frame = _frame_of(threads["hub-lock"])

    text = format_stacks([("hub-lock", frame)])

    assert not is_idle(frame)
    assert text.startswith("--- hub-lock --- (innermost first)\n")
    assert " _hold: lock.acquire()" in _frame_lines(text)[0]


def test_ui_stack_is_cut_at_loop_code() -> None:
    text = _format_here(test_ui_stack_is_cut_at_loop_code.__code__)

    lines = _frame_lines(text)
    assert text.startswith(f"--- {UI_NAME} --- (innermost first)\n")
    assert len(lines) == 1
    assert " _format_here: " in lines[0]
    assert "test_ui_stack_is_cut_at_loop_code" not in text
    assert "_pytest" not in text


def test_ui_with_nothing_inside_the_loop_is_one_line() -> None:
    text = format_stacks([(UI_NAME, sys._getframe())], loop_code=sys._getframe().f_code)

    assert text == UI_AT_LOOP


def test_without_loop_code_the_ui_stack_is_full() -> None:
    text = _format_here(None)

    assert "test_without_loop_code_the_ui_stack_is_full" in text
    assert "_pytest" in text


def test_frames_are_listed_innermost_first() -> None:
    lines = _frame_lines(_format_here(None))

    assert lines[0].startswith("core/test_stall_text.py:")
    assert " _format_here: " in lines[0]
    assert " test_frames_are_listed_innermost_first: " in lines[1]


def _recurse(depth: int) -> str:
    if depth == 0:
        return format_stacks([(UI_NAME, sys._getframe())])
    return _recurse(depth - 1)


def test_long_text_is_cut_keeping_the_innermost_frame() -> None:
    text = _recurse(300)

    assert len(text) <= MAX_STALL_TEXT + 1
    assert text.endswith("…")
    first = _frame_lines(text)[0]
    assert " _recurse: " in first
    assert "format_stacks" in first


def test_stall_text_leaves_room_below_the_export_cap() -> None:
    assert MAX_STALL_TEXT + MAX_CPU_TEXT + 200 <= diagnostics.MAX_TEXT


def test_format_cpu_lists_largest_delta_first_with_two_decimals() -> None:
    names = {1: UI_NAME, 2: "hub-publish-0", 3: "hub-cycle-0"}
    before = {1: 1.0, 2: 5.0, 3: 2.0}
    after = {1: 2.2, 2: 5.85, 3: 2.0}

    text = format_cpu(names, before, after)

    assert text == "CPU over stall: UI 1.20 s, hub-publish-0 0.85 s, hub-cycle-0 0.00 s"


def test_format_cpu_leaves_out_threads_missing_from_either_sample() -> None:
    names = {1: UI_NAME, 2: "hub-gone-0", 3: "hub-new-0"}
    before = {1: 1.0, 2: 1.0}
    after = {1: 1.5, 3: 9.0}

    assert format_cpu(names, before, after) == "CPU over stall: UI 0.50 s"


def test_format_cpu_without_data_is_empty() -> None:
    assert format_cpu({}, {}, {}) == ""
    assert format_cpu({1: UI_NAME}, {}, {1: 1.0}) == ""


def test_format_cpu_cuts_a_long_line() -> None:
    names = {i: f"hub-worker-{i:03d}" for i in range(50)}
    before = dict.fromkeys(names, 0.0)
    after = {i: float(i) for i in names}

    text = format_cpu(names, before, after)

    assert len(text) == MAX_CPU_TEXT + 1
    assert text.endswith("…")
    assert text.startswith("CPU over stall: hub-worker-049 49.00 s, ")


def test_stall_ms_reads_the_duration() -> None:
    assert stall_ms("UI stalled 700 ms\n--- UI --- idle") == 700
    assert stall_ms("other") is None
