"""Tests for hub.core.log_buffer: ring buffer, level parsing and the level rule."""

from __future__ import annotations

import logging
import sys
import threading
from collections.abc import Iterator

import pytest

from mcp_coder.hub.core.log_buffer import (
    HUB_FILE_ID,
    LAUNCH_FILE_ID,
    LOG_BUFFER_ID,
    LOG_LEVELS,
    LogLine,
    RingBufferHandler,
    parse_log_level,
    set_log_level,
)


def _record(
    msg: object = "line",
    *,
    level: int = logging.INFO,
    name: str = "mcp_coder.hub.probe",
    **extra: object,
) -> logging.LogRecord:
    return logging.makeLogRecord(
        {
            "msg": msg,
            "levelno": level,
            "levelname": logging.getLevelName(level),
            "name": name,
            **extra,
        }
    )


def _feed(handler: RingBufferHandler, count: int) -> None:
    for index in range(count):
        handler.handle(_record(f"line {index}"))


def test_buffer_keeps_last_2000_lines() -> None:
    handler = RingBufferHandler()
    _feed(handler, 2050)
    lines = handler.snapshot_since(0)
    assert len(lines) == 2000
    assert [line.seq for line in lines] == list(range(51, 2051))


def test_custom_capacity() -> None:
    handler = RingBufferHandler(capacity=3)
    _feed(handler, 5)
    assert [line.seq for line in handler.snapshot_since(0)] == [3, 4, 5]


def test_snapshot_since() -> None:
    handler = RingBufferHandler()
    _feed(handler, 5)
    all_lines = handler.snapshot_since(0)
    assert [line.seq for line in all_lines] == [1, 2, 3, 4, 5]
    assert handler.snapshot_since(all_lines[-1].seq) == []
    assert [line.seq for line in handler.snapshot_since(2)] == [3, 4, 5]


def test_snapshot_returns_new_list() -> None:
    handler = RingBufferHandler()
    _feed(handler, 2)
    first = handler.snapshot_since(0)
    first.clear()
    assert len(handler.snapshot_since(0)) == 2


def test_threads_produce_unique_contiguous_seqs() -> None:
    handler = RingBufferHandler()
    start = threading.Barrier(8)

    def worker() -> None:
        start.wait()
        _feed(handler, 500)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    seqs = [line.seq for line in handler.snapshot_since(0)]
    assert len(seqs) == 2000
    assert seqs == list(range(2001, 4001))


def test_line_fields() -> None:
    handler = RingBufferHandler()
    record = _record("hello %s", level=logging.WARNING, name="probe.x", args=("w",))
    handler.handle(record)
    (line,) = handler.snapshot_since(0)
    assert isinstance(line, LogLine)
    assert line.seq == 1
    assert line.message == "hello w"
    assert line.level == logging.WARNING
    assert line.logger == "probe.x"
    assert line.time == record.created
    assert line.exc_text is None


def test_exc_info_is_formatted() -> None:
    handler = RingBufferHandler()
    try:
        raise ValueError("boom")
    except ValueError:
        handler.handle(_record("failed", level=logging.ERROR, exc_info=sys.exc_info()))
    (line,) = handler.snapshot_since(0)
    assert line.exc_text is not None
    assert "ValueError" in line.exc_text


def test_bad_message_stores_raw_msg() -> None:
    handler = RingBufferHandler()
    handler.handle(_record("%d", args=("x",)))
    (line,) = handler.snapshot_since(0)
    assert line.message == "%d"


def test_subscriber_called_once_per_record() -> None:
    handler = RingBufferHandler()
    calls: list[int] = []

    def callback() -> None:
        calls.append(1)

    handler.subscribe(callback)
    _feed(handler, 3)
    assert len(calls) == 3
    handler.unsubscribe(callback)
    _feed(handler, 2)
    assert len(calls) == 3


def test_unsubscribe_unknown_callback_is_noop() -> None:
    handler = RingBufferHandler()
    handler.unsubscribe(lambda: None)
    _feed(handler, 1)
    assert len(handler.snapshot_since(0)) == 1


def test_raising_subscriber_does_not_break_logging() -> None:
    handler = RingBufferHandler()
    calls: list[int] = []

    def failing() -> None:
        raise RuntimeError("subscriber failed")

    handler.subscribe(failing)
    handler.subscribe(lambda: calls.append(1))
    _feed(handler, 2)
    assert len(handler.snapshot_since(0)) == 2
    assert len(calls) == 2


def test_log_levels_order() -> None:
    assert LOG_LEVELS == ("DEBUG", "INFO", "WARNING", "ERROR")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("DEBUG", logging.DEBUG),
        ("INFO", logging.INFO),
        ("WARNING", logging.WARNING),
        ("ERROR", logging.ERROR),
        ("OUTPUT", None),
        ("info", None),
        ("", None),
        (None, None),
        (20, None),
        (["INFO"], None),
    ],
)
def test_parse_log_level(value: object, expected: int | None) -> None:
    assert parse_log_level(value) == expected


@pytest.fixture
def root_level() -> Iterator[logging.Logger]:
    """Yield the root logger and restore its level afterwards."""
    root = logging.getLogger()
    saved = root.level
    try:
        yield root
    finally:
        root.setLevel(saved)


def _own_handlers() -> dict[str, logging.Handler]:
    return {HUB_FILE_ID: logging.NullHandler(), LOG_BUFFER_ID: RingBufferHandler()}


def test_set_log_level_foreign_handler_lower(
    root_level: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = _own_handlers()
    console = logging.NullHandler(logging.INFO)
    monkeypatch.setattr(root_level, "handlers", [console, *own.values()])
    set_log_level(own, logging.WARNING)
    assert own[HUB_FILE_ID].level == logging.WARNING
    assert own[LOG_BUFFER_ID].level == logging.WARNING
    assert root_level.level == logging.INFO
    assert console.level == logging.INFO


def test_set_log_level_foreign_handler_higher(
    root_level: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = _own_handlers()
    console = logging.NullHandler(logging.ERROR)
    monkeypatch.setattr(root_level, "handlers", [console, *own.values()])
    set_log_level(own, logging.WARNING)
    assert root_level.level == logging.WARNING


def test_set_log_level_no_foreign_handler(
    root_level: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = _own_handlers()
    monkeypatch.setattr(root_level, "handlers", list(own.values()))
    set_log_level(own, logging.DEBUG)
    assert root_level.level == logging.DEBUG
    assert own[HUB_FILE_ID].level == logging.DEBUG


def test_set_log_level_keeps_launch_file_and_counts_it_for_the_root(
    root_level: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    launch = logging.NullHandler(logging.INFO)
    handlers = {**_own_handlers(), LAUNCH_FILE_ID: launch}
    monkeypatch.setattr(root_level, "handlers", list(handlers.values()))
    set_log_level(handlers, logging.WARNING)
    assert handlers[HUB_FILE_ID].level == logging.WARNING
    assert handlers[LOG_BUFFER_ID].level == logging.WARNING
    assert launch.level == logging.INFO
    assert root_level.level == logging.INFO


def test_set_log_level_partial_mapping_and_other_entries(
    root_level: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = logging.NullHandler(logging.ERROR)
    buffer = RingBufferHandler()
    handlers: dict[str, logging.Handler] = {LOG_BUFFER_ID: buffer, "other": other}
    monkeypatch.setattr(root_level, "handlers", [buffer, other])
    set_log_level(handlers, logging.WARNING)
    assert buffer.level == logging.WARNING
    assert other.level == logging.ERROR
    assert root_level.level == logging.WARNING


def test_set_log_level_other_mapping_entry_counts_for_the_root(
    root_level: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = logging.NullHandler(logging.DEBUG)
    buffer = RingBufferHandler()
    handlers: dict[str, logging.Handler] = {LOG_BUFFER_ID: buffer, "other": other}
    monkeypatch.setattr(root_level, "handlers", [buffer, other])
    set_log_level(handlers, logging.WARNING)
    assert other.level == logging.DEBUG
    assert root_level.level == logging.DEBUG
