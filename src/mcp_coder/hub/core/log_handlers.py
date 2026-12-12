"""Log handlers of the hub: built by ``build_engine``, attached by ``HubEngine.start()``.

``hub_file`` and ``log_buffer`` start at the saved ``log.level``;
``launch_file`` is fixed at INFO and keeps the bot / launch lines only, so
they survive a DEBUG-level ``hub.log`` rotation. No factory touches the root
logger, since ``build_engine`` also runs without ``start()``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

from mcp_coder.utils.user_app_data import get_user_app_data_dir

from .cycles import bot_summary, launch_log
from .log_buffer import (
    HUB_FILE_ID,
    LAUNCH_FILE_ID,
    LOG_BUFFER_ID,
    RingBufferHandler,
    parse_log_level,
)
from .settings import Settings

HUB_LOG_MAX_BYTES = 5 * 1024 * 1024
"""Size at which ``hub.log`` rotates."""

HUB_LOG_BACKUPS = 3
"""Number of rotated ``hub.log.N`` files kept."""

LAUNCH_LOG_MAX_BYTES = 1024 * 1024
"""Size at which ``hub-launch.log`` rotates."""

LAUNCH_LOG_BACKUPS = 3
"""Number of rotated ``hub-launch.log.N`` files kept."""

LAUNCH_LOGGERS: frozenset[str] = frozenset(
    {bot_summary.LOGGER_NAME, launch_log.LOGGER_NAME}
)
"""The bot and launch loggers: ``hub-launch.log`` and the log view's
"Launches only" filter both select by them."""

_HUB_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


@dataclass(frozen=True)
class LogHandlerSpec:
    """A log handler factory; ``order`` fixes the build order."""

    id: str
    order: int
    factory: Callable[[Settings], logging.Handler]


def hub_log_path() -> Path:
    """Return the user's ``hub.log`` path (``<app data>/logs/hub.log``)."""
    return get_user_app_data_dir("mcp_coder") / "logs" / "hub.log"


def _start_level(settings: Settings) -> int:
    """Return the start level of a hub handler.

    Returns:
        The saved ``log.level``; INFO when invalid (``run_hub`` warns, not
        the factory).
    """
    level = parse_log_level(settings.get("log.level"))
    return logging.INFO if level is None else level


def _hub_file_handler(settings: Settings) -> logging.Handler:
    """Return the rotating ``hub.log`` handler; the file opens on the first record."""
    path = hub_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        path,
        maxBytes=HUB_LOG_MAX_BYTES,
        backupCount=HUB_LOG_BACKUPS,
        encoding="utf-8",
        delay=True,
    )
    handler.setFormatter(logging.Formatter(_HUB_LOG_FORMAT))
    handler.setLevel(_start_level(settings))
    return handler


def _log_buffer_handler(settings: Settings) -> logging.Handler:
    """Return the in-memory ring buffer of recent log lines."""
    handler = RingBufferHandler()
    handler.setLevel(_start_level(settings))
    return handler


def hub_launch_log_path() -> Path:
    """Return the user's ``hub-launch.log`` path (``<app data>/logs/hub-launch.log``)."""
    return get_user_app_data_dir("mcp_coder") / "logs" / "hub-launch.log"


def _is_launch_record(record: logging.LogRecord) -> bool:
    """Return whether ``record`` comes from a ``LAUNCH_LOGGERS`` logger or a child."""
    name = record.name
    return any(name == n or name.startswith(f"{n}.") for n in LAUNCH_LOGGERS)


def _launch_file_handler(settings: Settings) -> logging.Handler:
    """Return the rotating ``hub-launch.log`` handler at INFO, whatever ``log.level``.

    The file opens on the first record.
    """
    del settings
    path = hub_launch_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        path,
        maxBytes=LAUNCH_LOG_MAX_BYTES,
        backupCount=LAUNCH_LOG_BACKUPS,
        encoding="utf-8",
        delay=True,
    )
    handler.setFormatter(logging.Formatter(_HUB_LOG_FORMAT))
    handler.setLevel(logging.INFO)
    handler.addFilter(_is_launch_record)
    return handler


HUB_FILE = LogHandlerSpec(HUB_FILE_ID, 10, _hub_file_handler)
LOG_BUFFER = LogHandlerSpec(LOG_BUFFER_ID, 20, _log_buffer_handler)
LAUNCH_FILE = LogHandlerSpec(LAUNCH_FILE_ID, 30, _launch_file_handler)

LOG_HANDLERS: list[LogHandlerSpec] = [HUB_FILE, LOG_BUFFER, LAUNCH_FILE]


def build_log_handlers(
    specs: Sequence[LogHandlerSpec], settings: Settings
) -> dict[str, logging.Handler]:
    """Build every handler in ``order``.

    Returns:
        The handlers by spec id, inserted in ``order``.
    """
    return {
        spec.id: spec.factory(settings)
        for spec in sorted(specs, key=lambda spec: spec.order)
    }
