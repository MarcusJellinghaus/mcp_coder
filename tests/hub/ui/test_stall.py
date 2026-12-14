"""Tests for the UI stall logger: heartbeat, watcher pass, stack sampling."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from typing import Any

import pytest

from mcp_coder.hub.core.log_buffer import HUB_FILE_ID, LOG_BUFFER_ID
from tests.hub.builders import wait_for_top_frame

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtCore")

_STALL_LOGGER = "mcp_coder.hub.ui.stall"


class _Clock:
    """A settable monotonic clock."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _handlers(level: int) -> dict[str, logging.Handler]:
    file_handler = logging.Handler()
    file_handler.setLevel(level)
    buffer_handler = logging.Handler()
    buffer_handler.setLevel(level)
    return {HUB_FILE_ID: file_handler, LOG_BUFFER_ID: buffer_handler}


def _watch(level: int, clock: _Clock) -> Any:
    from mcp_coder.hub.ui.stall import StallWatch

    return StallWatch(_handlers(level), clock=clock)


def _stall_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == _STALL_LOGGER]


def _stall(watch: Any, clock: _Clock, seconds: float) -> None:
    """Beat at 0, check at ``seconds``, then beat and check again.

    The next beat is due at 0.1 s, so the UI is late by ``seconds - 0.1``.
    """
    clock.now = 0.0
    watch.beat()
    clock.now = seconds
    watch.check()
    watch.beat()
    watch.check()


def test_stall_logs_one_warning_with_duration_and_stacks(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=_STALL_LOGGER)
    clock = _Clock()
    watch = _watch(logging.INFO, clock)

    watch.beat()
    clock.now = 0.7
    watch.check()
    clock.now = 0.8
    watch.beat()
    watch.check()
    watch.check()

    records = _stall_records(caplog)
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    message = records[0].getMessage()
    assert "700 ms" in message
    assert "--- UI ---" in message


def test_short_stall_at_info_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger=_STALL_LOGGER)
    clock = _Clock()
    watch = _watch(logging.INFO, clock)

    _stall(watch, clock, 0.4)

    assert not _stall_records(caplog)


def test_block_within_beat_period_and_debug_threshold_is_not_flagged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=_STALL_LOGGER)
    clock = _Clock()
    watch = _watch(logging.DEBUG, clock)

    # 250 ms since the last beat = 150 ms late: below the 200 ms threshold.
    _stall(watch, clock, 0.25)

    assert not _stall_records(caplog)


def test_short_stall_at_debug_logs_a_debug_record(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=_STALL_LOGGER)
    clock = _Clock()
    watch = _watch(logging.DEBUG, clock)

    _stall(watch, clock, 0.4)

    records = _stall_records(caplog)
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG
    assert "300 ms" in records[0].getMessage()


def test_threshold_follows_the_handler_level_at_each_check() -> None:
    from mcp_coder.hub.ui.stall import DEBUG_SECONDS, WARN_SECONDS, StallWatch

    handlers = _handlers(logging.INFO)
    watch = StallWatch(handlers, clock=_Clock())
    assert watch.threshold() == WARN_SECONDS

    handlers[LOG_BUFFER_ID].setLevel(logging.DEBUG)
    assert watch.threshold() == DEBUG_SECONDS


def test_sleep_sized_gap_is_dropped(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger=_STALL_LOGGER)
    clock = _Clock()
    watch = _watch(logging.INFO, clock)

    _stall(watch, clock, 40.0)

    assert not _stall_records(caplog)


@pytest.fixture(name="named_thread")
def fixture_named_thread() -> Iterator[str]:
    """Run a thread per name in ``hub-test-0`` and ``stall-watch`` until teardown.

    ``hub-test-0`` has reached ``Condition.wait`` when the fixture yields.
    """
    stop = threading.Event()
    threads = [
        threading.Thread(target=stop.wait, name=name, daemon=True)
        for name in ("hub-test-0", "stall-watch")
    ]
    for thread in threads:
        thread.start()
    try:
        wait_for_top_frame(threads[0], threading.Condition.wait.__code__)
        yield "hub-test-0"
    finally:
        stop.set()
        for thread in threads:
            thread.join()


def test_sample_stacks_covers_ui_and_hub_threads(named_thread: str) -> None:
    from mcp_coder.hub.ui.stall import sample_stacks

    # Cut at this test: the full pytest stack alone can exceed the text cap.
    text = sample_stacks(
        threading.get_ident(),
        test_sample_stacks_covers_ui_and_hub_threads.__code__,
    )

    assert "--- UI --- (innermost first)\nui/stall.py:" in text
    assert f"--- {named_thread} --- idle" in text
    assert "--- stall-watch ---" not in text


class _CpuTimes:
    """Fake ``cpu_times``: the UI thread's CPU seconds grow by 0.4 per call."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> dict[int, float]:
        self.calls += 1
        return {threading.get_native_id(): 1.0 + 0.4 * self.calls}


def test_stall_record_carries_cpu_line_before_the_stacks(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from mcp_coder.hub.ui.stall import StallWatch

    caplog.set_level(logging.DEBUG, logger=_STALL_LOGGER)
    clock = _Clock()
    cpu_times = _CpuTimes()
    watch = StallWatch(_handlers(logging.INFO), clock=clock, cpu_times=cpu_times)

    _stall(watch, clock, 0.8)

    records = _stall_records(caplog)
    assert len(records) == 1
    message = records[0].getMessage()
    assert cpu_times.calls == 2
    assert "\nCPU over stall: UI 0.40 s\n" in message
    assert message.index("CPU over stall: UI") < message.index("--- UI ---")


def test_stall_record_without_cpu_data_has_only_the_stacks(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from mcp_coder.hub.ui.stall import StallWatch

    caplog.set_level(logging.DEBUG, logger=_STALL_LOGGER)
    clock = _Clock()
    watch = StallWatch(_handlers(logging.INFO), clock=clock, cpu_times=dict)

    _stall(watch, clock, 0.8)

    records = _stall_records(caplog)
    assert len(records) == 1
    message = records[0].getMessage()
    assert "CPU over stall" not in message
    assert message.startswith("UI stalled 700 ms\n--- UI ---")


def test_watched_threads_labels_ui_and_hub_threads(named_thread: str) -> None:
    from mcp_coder.hub.ui.stall import THREAD_NAME, watched_threads

    names = watched_threads(threading.get_ident())

    assert names[threading.get_native_id()] == "UI"
    assert named_thread in names.values()
    assert THREAD_NAME not in names.values()


def test_thread_cpu_times_covers_this_thread() -> None:
    from mcp_coder.hub.ui.stall import thread_cpu_times

    times = thread_cpu_times()

    assert threading.get_native_id() in times
    assert times[threading.get_native_id()] >= 0.0


@pytest.mark.usefixtures("qtbot")
def test_start_runs_a_daemon_watcher_until_stop() -> None:
    from mcp_coder.hub.ui.stall import THREAD_NAME, StallWatch

    watch = StallWatch(_handlers(logging.INFO))

    watch.start()
    try:
        running = [t for t in threading.enumerate() if t.name == THREAD_NAME]
        assert len(running) == 1
        assert running[0].daemon
    finally:
        watch.stop()

    assert not [t for t in threading.enumerate() if t.name == THREAD_NAME]
