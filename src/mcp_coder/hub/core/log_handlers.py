"""Log handlers the engine installs on the root logger while it runs."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .settings import Settings


@dataclass(frozen=True)
class LogHandlerSpec:
    """A log handler factory; ``order`` fixes the build order."""

    id: str
    order: int
    factory: Callable[[Settings], logging.Handler]


LOG_HANDLERS: list[LogHandlerSpec] = []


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
