"""Qt-free ring buffer of recent log lines and the hub's log level rule.

``log_handlers`` imports this module, never the other way round, so the handler
ids live here.
"""

from __future__ import annotations

import contextlib
import logging
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass

HUB_FILE_ID = "hub_file"
"""Handler id of the rotating ``hub.log`` file handler."""

LOG_BUFFER_ID = "log_buffer"
"""Handler id of the in-memory :class:`RingBufferHandler`."""

LAUNCH_LOG_ID = "hub_launch"
"""Handler id of the rotating ``hub-launch.log`` file handler."""

_LEVELS: dict[str, int] = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
}

LOG_LEVELS: tuple[str, ...] = tuple(_LEVELS)
"""Level names the user can choose, lowest first."""


@dataclass(frozen=True)
class LogLine:
    """One stored log record; ``seq`` is monotonic and starts at 1."""

    seq: int
    time: float
    level: int
    logger: str
    message: str
    exc_text: str | None


class RingBufferHandler(logging.Handler):
    """Keep the last ``capacity`` log lines in memory.

    All state is guarded by the handler's own ``lock`` (an ``RLock``).
    Subscribers are called from ``emit`` on any thread, under the handler
    lock, once per record. A subscriber must not block or log.
    """

    def __init__(self, capacity: int = 2000) -> None:
        super().__init__()
        self._lines: deque[LogLine] = deque(maxlen=capacity)
        self._seq = 0
        self._subscribers: list[Callable[[], None]] = []
        self._formatter = logging.Formatter()

    @property
    def _guard(self) -> contextlib.AbstractContextManager[bool]:
        """Return the handler's own ``lock``; ``Handler.__init__`` always sets it.

        Typed as a context manager: typeshed declares ``Handler.lock`` as
        ``threading.Lock`` while CPython creates an ``RLock``; callers only
        use it in ``with``.

        Raises:
            RuntimeError: If the handler has no lock.
        """
        lock = self.lock
        if lock is None:
            raise RuntimeError("RingBufferHandler has no lock")
        return lock

    def emit(self, record: logging.LogRecord) -> None:
        """Store ``record`` and notify the subscribers.

        Subscribers run on the logging thread, under the handler lock; their
        exceptions are swallowed so logging never breaks.
        """
        try:
            message = record.getMessage()
        except Exception:  # pylint: disable=broad-exception-caught
            message = str(record.msg)
        exc_text = (
            self._formatter.formatException(record.exc_info)
            if record.exc_info and record.exc_info[0]
            else None
        )
        with self._guard:
            self._seq += 1
            self._lines.append(
                LogLine(
                    self._seq,
                    record.created,
                    record.levelno,
                    record.name,
                    message,
                    exc_text,
                )
            )
            for callback in list(self._subscribers):
                # Never log from inside a log handler.
                with contextlib.suppress(Exception):
                    callback()

    def snapshot_since(self, seq: int) -> list[LogLine]:
        """Return the stored lines with a ``seq`` above ``seq``, oldest first."""
        with self._guard:
            lines = list(self._lines)
        return [line for line in lines if line.seq > seq]

    def subscribe(self, callback: Callable[[], None]) -> None:
        """Call ``callback`` after each stored record.

        It runs from ``emit`` on any thread, under the handler lock, and must
        not block or log.
        """
        with self._guard:
            self._subscribers.append(callback)

    def unsubscribe(self, callback: Callable[[], None]) -> None:
        """Stop calling ``callback``; an unknown callback is a no-op."""
        with self._guard:
            if callback in self._subscribers:
                self._subscribers.remove(callback)


def parse_log_level(value: object) -> int | None:
    """Return the level for exactly ``DEBUG``, ``INFO``, ``WARNING`` or ``ERROR``.

    Returns:
        The ``logging`` level, or ``None`` for any other value.
    """
    if isinstance(value, str) and value in _LEVELS:
        return _LEVELS[value]
    return None


def set_log_level(handlers: Mapping[str, logging.Handler], level: int) -> None:
    """Apply ``level`` to the hub's own handlers and lower the root as needed.

    The ``hub_file`` and ``log_buffer`` handlers get ``level``; levels are set
    on the handlers because loggers with an explicit level ignore the root.
    The root level becomes ``min(level, console level)``, where the console
    level is the lowest level of the root handlers not in ``handlers``.
    """
    for handler_id in (HUB_FILE_ID, LOG_BUFFER_ID):
        handler = handlers.get(handler_id)
        if handler is not None:
            handler.setLevel(level)
    root = logging.getLogger()
    leveled = {
        handlers[hid]
        for hid in (HUB_FILE_ID, LOG_BUFFER_ID)
        if hid in handlers
    }
    others = [handler.level for handler in root.handlers if handler not in leveled]
    root.setLevel(min([level, *others]))
