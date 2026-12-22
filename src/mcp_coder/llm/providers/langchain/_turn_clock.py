"""Elapsed-time bookkeeping of one streamed agent turn.

``_ask_agent_stream`` asks :class:`TurnClock` two questions: whether an empty
queue wait may raise the inactivity timeout, and whether the turn has run past
its overall cap. Time a human spends on a pending approval counts for neither.
"""

from __future__ import annotations

import time
from collections.abc import Callable


class TurnClock:
    """Elapsed time of one agent turn, with human approval pauses deducted.

    A pending approval suspends both timeouts as a timestamped *window*, not as
    keepalive events: the overall cap is checked inside the consumer loop after
    ``q.get()`` returns, so keepalives would arm it rather than reset it, and
    they would also reach the session .jsonl and the replay path.
    """

    def __init__(
        self,
        overall: float,
        pending: Callable[[], int] | None = None,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        """Start the clock.

        Args:
            overall: Overall cap in seconds, compared against :meth:`elapsed`.
            pending: Returns the number of approvals awaiting a human; ``None``
                means the turn never pauses.
            now: Monotonic time source in seconds.
        """
        self._overall = overall
        self._pending = pending
        self._now = now
        self._start = now()
        self._paused = 0.0
        self._pause_began: float | None = None
        self._epoch = 0
        self._epoch_at_wait_start = 0

    def begin_wait(self) -> None:
        """Snapshot the pause epoch; call it BEFORE each queue wait."""
        self._epoch_at_wait_start = self._epoch

    def sync_pause(self) -> None:
        """Open or close the pending window from the ``pending`` count."""
        waiting = self._pending is not None and self._pending() > 0
        now = self._now()
        if waiting and self._pause_began is None:
            self._pause_began = now
        elif not waiting and self._pause_began is not None:
            self._paused += (
                now - self._pause_began
            )  # real wall time, not `timeout` units
            self._pause_began = None
            # ... and the inactivity budget of any wait this window overlapped
            # is void (see `inactivity_expired`).
            self._epoch += 1

    def inactivity_expired(self) -> bool:
        """Return whether an empty queue wait may raise the inactivity timeout.

        Re-wait on a still-open pause, and equally on one that opened and
        closed inside this wait: ``q.get`` gives every call a fresh
        ``timeout``, so a pause overlapping the wait would otherwise eat the
        whole budget and trip the inactivity error moments after the user
        approved. Only a wait with no pause at all may raise.
        """
        self.sync_pause()
        return self._pause_began is None and self._epoch == self._epoch_at_wait_start

    def overall_exceeded(self) -> bool:
        """Return whether the unpaused time has passed the overall cap."""
        return self.elapsed() > self._overall

    def elapsed(self) -> float:
        """Return the turn's elapsed time with every human pause deducted."""
        now = self._now()
        open_window = now - self._pause_began if self._pause_began is not None else 0.0
        return (now - self._start) - self._paused - open_window
