"""Daemon worker pools: a queue plus daemon threads, each job resolving a ``Future``.

Daemon threads never block interpreter exit, so a hung worker cannot keep the
hub process alive; ``shutdown`` waits only up to its timeout.
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any, TypeVar

T = TypeVar("T")

_Job = tuple["Future[Any]", Callable[..., Any], tuple[object, ...]]


class DaemonWorkers:
    """``count`` daemon threads named ``f"{name}-{i}"`` running jobs FIFO."""

    def __init__(self, name: str, count: int) -> None:
        self._queue: queue.SimpleQueue[_Job | None] = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._closed = False
        self._threads = [
            threading.Thread(target=self._loop, name=f"{name}-{i}", daemon=True)
            for i in range(count)
        ]
        for thread in self._threads:
            thread.start()

    def submit(self, fn: Callable[..., T], *args: object) -> Future[T]:
        """Queue ``fn(*args)``; its result or exception reaches the returned future.

        Returns:
            The job's future.

        Raises:
            RuntimeError: The pool was shut down.
        """
        future: Future[T] = Future()
        with self._lock:
            if self._closed:
                raise RuntimeError("Worker pool is shut down")
            self._queue.put((future, fn, args))
        return future

    def _loop(self) -> None:
        while True:
            job = self._queue.get()
            if job is None:
                return
            future, fn, args = job
            if not future.set_running_or_notify_cancel():
                continue
            try:
                result = fn(*args)
            except BaseException as exc:  # pylint: disable=broad-exception-caught
                future.set_exception(exc)
            else:
                future.set_result(result)

    def shutdown(self, timeout: float | None) -> None:
        """Stop the workers after the queued jobs; join up to ``timeout`` in total.

        ``None`` waits until every worker returned. A worker still running a
        job after the timeout is left behind (it is a daemon thread).
        """
        with self._lock:
            if not self._closed:
                self._closed = True
                for _ in self._threads:
                    self._queue.put(None)
        deadline = None if timeout is None else time.monotonic() + timeout
        for thread in self._threads:
            if thread is threading.current_thread():
                continue
            if deadline is None:
                thread.join()
            else:
                thread.join(max(0.0, deadline - time.monotonic()))
