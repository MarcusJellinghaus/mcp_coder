"""Future helpers for the hub engine."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from concurrent.futures import Future
from typing import TypeVar

from .results import RefreshOutcome

T = TypeVar("T")


def resolved(value: T) -> Future[T]:
    """Return a future already resolved with ``value``."""
    future: Future[T] = Future()
    future.set_result(value)
    return future


def combine(subs: Sequence[Future[RefreshOutcome]]) -> Future[RefreshOutcome]:
    """Return a future resolving once every sub-future resolved.

    Returns:
        ``ERROR`` if any sub-future ended in ``ERROR``, else ``PAUSED`` if any
        ended in ``PAUSED``, else ``DONE``.
    """
    combined: Future[RefreshOutcome] = Future()
    if not subs:
        combined.set_result(RefreshOutcome.DONE)
        return combined
    lock = threading.Lock()
    remaining = [len(subs)]

    def on_done(_sub: Future[RefreshOutcome]) -> None:
        with lock:
            remaining[0] -= 1
            if remaining[0]:
                return
        outcomes = {sub.result() for sub in subs}
        for outcome in (RefreshOutcome.ERROR, RefreshOutcome.PAUSED):
            if outcome in outcomes:
                combined.set_result(outcome)
                return
        combined.set_result(RefreshOutcome.DONE)

    for sub in subs:
        sub.add_done_callback(on_done)
    return combined
