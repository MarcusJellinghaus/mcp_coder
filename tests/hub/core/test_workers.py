"""Tests for hub.core.workers: ``DaemonWorkers``."""

from __future__ import annotations

import threading
import time
import uuid

import pytest

from mcp_coder.hub.core.workers import DaemonWorkers


def _name() -> str:
    return f"test-{uuid.uuid4().hex[:8]}"


def test_result_reaches_future() -> None:
    workers = DaemonWorkers(_name(), 1)
    try:
        assert workers.submit(lambda x: x + 1, 1).result(timeout=5) == 2
    finally:
        workers.shutdown(None)


def test_exception_reaches_future() -> None:
    def fail() -> None:
        raise ValueError("boom")

    workers = DaemonWorkers(_name(), 1)
    try:
        with pytest.raises(ValueError, match="boom"):
            workers.submit(fail).result(timeout=5)
    finally:
        workers.shutdown(None)


def test_one_worker_runs_jobs_fifo() -> None:
    gate = threading.Event()
    order: list[int] = []
    workers = DaemonWorkers(_name(), 1)
    try:
        workers.submit(gate.wait, 5)
        futures = [workers.submit(order.append, i) for i in range(5)]
        gate.set()
        for future in futures:
            future.result(timeout=5)
        assert order == [0, 1, 2, 3, 4]
    finally:
        gate.set()
        workers.shutdown(None)


def test_threads_are_named_daemons() -> None:
    name = _name()
    workers = DaemonWorkers(name, 2)
    try:
        threads = [t for t in threading.enumerate() if t.name.startswith(f"{name}-")]
        assert sorted(t.name for t in threads) == [f"{name}-0", f"{name}-1"]
        assert all(t.daemon for t in threads)
    finally:
        workers.shutdown(None)


def test_shutdown_with_timeout_returns_while_a_job_blocks() -> None:
    gate = threading.Event()
    started = threading.Event()

    def block() -> None:
        started.set()
        gate.wait(10)

    workers = DaemonWorkers(_name(), 1)
    try:
        workers.submit(block)
        assert started.wait(5)
        begin = time.monotonic()
        workers.shutdown(0.1)
        assert time.monotonic() - begin < 2
    finally:
        gate.set()


def test_submit_after_shutdown_raises() -> None:
    workers = DaemonWorkers(_name(), 1)
    workers.shutdown(None)
    with pytest.raises(RuntimeError):
        workers.submit(lambda: None)
