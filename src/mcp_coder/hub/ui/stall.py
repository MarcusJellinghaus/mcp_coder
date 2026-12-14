"""Stall logger: reports when the UI thread stops serving its event loop.

A ``QTimer`` on the UI thread records a heartbeat every ``BEAT_MS``; the
``stall-watch`` daemon thread checks it every ``POLL_SECONDS``. Once the beat is
late by the threshold, the watcher samples the stacks of the UI thread and of
every ``hub-*`` thread once, plus their CPU times (psutil), and logs one record
when the beat resumes.

The record is condensed (``hub/core/stall_text.py``): one ``CPU over stall:``
line with the CPU seconds each of those threads used from detection to the end
of the stall, largest first (the time before the threshold was crossed is not
in it; a thread that exits during the stall is left out); then the stacks, one
line per frame, innermost first; the UI stack only down to the frame running
the event loop; an idle ``hub-*`` thread as one line; the whole text capped.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable, Mapping
from types import CodeType, FrameType

import psutil
from PySide6.QtCore import QTimer

from ..core.log_buffer import HUB_FILE_ID, LOG_BUFFER_ID
from ..core.stall_text import (
    STALL_LOGGER,
    STALL_MESSAGE,
    UI_NAME,
    format_cpu,
    format_stacks,
)

__all__ = [
    "BEAT_MS",
    "DEBUG_SECONDS",
    "POLL_SECONDS",
    "SLEEP_GAP_SECONDS",
    "THREAD_NAME",
    "WARN_SECONDS",
    "StallWatch",
    "sample_stacks",
    "thread_cpu_times",
    "watched_threads",
]

WARN_SECONDS = 0.5
"""Stalls at least this long are logged as WARNING."""

DEBUG_SECONDS = 0.2
"""Threshold while the ``hub.log`` or log-dock handler is at DEBUG."""

SLEEP_GAP_SECONDS = 30.0
"""Longer gaps are system sleep or a debugger pause, not stalls; dropped."""

BEAT_MS = 100
"""Heartbeat interval of the UI-thread timer."""

POLL_SECONDS = 0.05
"""How often the watcher thread checks the heartbeat."""

THREAD_NAME = "stall-watch"
"""Watcher thread name; not ``hub-*``, so it never samples itself."""

_HUB_THREAD_PREFIX = "hub-"

logger = logging.getLogger(STALL_LOGGER)


def sample_stacks(ui_ident: int, loop_code: CodeType | None = None) -> str:
    """Stacks of the UI thread and every ``hub-*`` thread (sys._current_frames).

    Args:
        ui_ident: ``threading.get_ident()`` of the UI thread; labelled ``UI``.
        loop_code: Code of the frame running the event loop; the UI stack is
            cut there. ``None`` keeps the full UI stack.

    Returns:
        The condensed stacks, see ``stall_text.format_stacks``.
    """
    # Private but documented; the only way to read another thread's stack.
    frames = sys._current_frames()  # pylint: disable=protected-access
    labelled: list[tuple[str, int]] = [(UI_NAME, ui_ident)]
    labelled.extend(
        (thread.name, thread.ident)
        for thread in threading.enumerate()
        if thread.ident is not None
        and thread.ident != ui_ident
        and thread.name.startswith(_HUB_THREAD_PREFIX)
    )
    pairs: list[tuple[str, FrameType]] = []
    for name, ident in labelled:
        frame = frames.get(ident)
        if frame is not None:
            pairs.append((name, frame))
    return format_stacks(pairs, loop_code)


def thread_cpu_times() -> dict[int, float]:
    """User + system CPU seconds per native thread id of this process (psutil).

    Returns:
        ``{native id: seconds}``; ``{}`` when psutil fails.
    """
    try:
        threads = psutil.Process().threads()
    except (psutil.Error, OSError):
        return {}
    return {thread.id: thread.user_time + thread.system_time for thread in threads}


def watched_threads(ui_ident: int) -> dict[int, str]:
    """Native id -> label of the UI thread (``UI_NAME``) and every live ``hub-*`` thread.

    Args:
        ui_ident: ``threading.get_ident()`` of the UI thread.

    Returns:
        Labels by ``Thread.native_id``, the id psutil reports.
    """
    names: dict[int, str] = {}
    for thread in threading.enumerate():
        native_id = thread.native_id
        if native_id is None:
            continue
        if thread.ident == ui_ident:
            names[native_id] = UI_NAME
        elif thread.name.startswith(_HUB_THREAD_PREFIX):
            names[native_id] = thread.name
    return names


class StallWatch:
    """Heartbeat on the UI thread plus a watcher thread that logs stalls."""

    def __init__(
        self,
        handlers: Mapping[str, logging.Handler],
        *,
        clock: Callable[[], float] = time.monotonic,
        ui_ident: int | None = None,
        loop_code: CodeType | None = None,
        cpu_times: Callable[[], Mapping[int, float]] = thread_cpu_times,
    ) -> None:
        """Watch the calling thread, or ``ui_ident``, for stalls.

        Args:
            handlers: The hub's log handlers by id; the ``hub_file`` and
                ``log_buffer`` levels pick the threshold at every check.
            clock: Monotonic time source in seconds.
            ui_ident: Thread to watch; defaults to the constructing thread.
            loop_code: Code of the frame running the event loop; records list
                only the UI frames above it. ``None`` keeps the full UI stack.
            cpu_times: CPU seconds per native thread id; sampled at detection
                and at the end of each stall.
        """
        self._handlers = handlers
        self._clock = clock
        self._ui_ident = threading.get_ident() if ui_ident is None else ui_ident
        self._loop_code = loop_code
        self._cpu_times = cpu_times
        self._last = clock()
        self._start: float | None = None
        self._stacks = ""
        self._names: dict[int, str] = {}
        self._cpu: Mapping[int, float] = {}
        self._stop = threading.Event()
        self._timer: QTimer | None = None
        self._thread: threading.Thread | None = None

    def threshold(self) -> float:
        """Seconds of lateness that count as a stall.

        Read per check: the log dock and ``hub.json`` change the handler
        levels at runtime.

        Returns:
            ``DEBUG_SECONDS`` when the ``hub.log`` or log-dock handler passes
            DEBUG records, else ``WARN_SECONDS``.
        """
        for handler_id in (HUB_FILE_ID, LOG_BUFFER_ID):
            handler = self._handlers.get(handler_id)
            if handler is not None and handler.level <= logging.DEBUG:
                return DEBUG_SECONDS
        return WARN_SECONDS

    def beat(self) -> None:
        """Record a heartbeat; the timer slot on the UI thread."""
        self._last = self._clock()

    def check(self) -> None:
        """Run one watcher pass: detect a stall, or log one that has ended."""
        now = self._clock()
        last = self._last
        if self._start is None:
            # Lateness counts from when the next beat was due: the beat period
            # itself is no stall time.
            due = last + BEAT_MS / 1000
            if now - due >= self.threshold():
                self._start = due
                self._names = watched_threads(self._ui_ident)
                self._cpu = self._cpu_times()
                self._stacks = sample_stacks(self._ui_ident, self._loop_code)
            return
        if last <= self._start:
            return
        duration = last - self._start
        if duration <= SLEEP_GAP_SECONDS:
            cpu = format_cpu(self._names, self._cpu, self._cpu_times())
            text = f"{cpu}\n{self._stacks}" if cpu else self._stacks
            level = logging.WARNING if duration >= WARN_SECONDS else logging.DEBUG
            logger.log(level, STALL_MESSAGE, duration * 1000, text)
        self._reset()

    def start(self) -> None:
        """Start the heartbeat timer and the ``stall-watch`` daemon thread."""
        self._stop.clear()
        self._last = self._clock()
        self._timer = QTimer()
        self._timer.timeout.connect(self.beat)  # pylint: disable=no-member
        self._timer.start(BEAT_MS)
        self._thread = threading.Thread(target=self._run, name=THREAD_NAME, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the timer and the watcher thread; safe to call more than once.

        A stall still in progress is dropped. Quit-time stalls are therefore
        not logged: ``engine.stop()`` joins the cycle workers after the event
        loop has exited and detaches the ``hub.log`` / log-dock handlers in the
        same call, so the heartbeat never resumes while they are attached.
        """
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
        self._reset()

    def _reset(self) -> None:
        self._start = None
        self._stacks = ""
        self._names = {}
        self._cpu = {}

    def _run(self) -> None:
        while not self._stop.wait(POLL_SECONDS):
            self.check()
