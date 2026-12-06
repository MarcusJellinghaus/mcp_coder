"""Log handlers the engine installs on the root logger while it runs."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

from mcp_coder.utils.user_app_data import get_user_app_data_dir

from .settings import Settings

HUB_LOG_MAX_BYTES = 5 * 1024 * 1024
"""Size at which ``hub.log`` rotates."""

HUB_LOG_BACKUPS = 3
"""Number of rotated ``hub.log.N`` files kept."""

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


def _hub_file_handler(settings: Settings) -> logging.Handler:
    """Return the rotating ``hub.log`` handler; the file opens on the first record."""
    del settings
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
    return handler


HUB_FILE = LogHandlerSpec("hub_file", 10, _hub_file_handler)

LOG_HANDLERS: list[LogHandlerSpec] = [HUB_FILE]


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
