"""Effective-value rules for the keys `mcp-coder config get` may print.

Shared by the runtime getters in ``user_config.py``, so the CLI and the
runtime validate and default identically. Each helper takes the raw value
returned by ``get_config_values`` (already type-checked against the schema)
and returns ``(effective_value, warning_or_None)``. This module never reads
config and never imports ``user_config``.
"""

from collections.abc import Callable
from typing import TypeVar

DEFAULT_CACHE_REFRESH_MINUTES = 1440
DEFAULT_DISPATCH_DELAY_SECONDS = 15
DEFAULT_EPIC_RUN_LANES = 2
DEFAULT_EPIC_RUN_MERGE = "ask"
EPIC_RUN_MERGE_MODES = ("ask", "on", "off")


_Default = TypeVar("_Default", int, None)


def _positive_int(
    key: str, raw: object, default: _Default
) -> tuple[int | _Default, str | None]:
    """Resolve a positive-integer key, falling back to ``default``.

    bool is rejected although it subclasses int. A ``None`` default means the
    key has no default: an invalid value is ignored (treated as unset).

    Returns:
        ``(raw, None)`` for a positive int, ``(default, None)`` when unset,
        ``(default, warning)`` otherwise.
    """
    if raw is None:
        return default, None
    if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0:
        return raw, None
    fallback = "ignored" if default is None else f"using default {default}"
    return default, (
        f"Invalid {key} value '{raw}' (must be a positive integer), {fallback}"
    )


def _cache_refresh_minutes(raw: object) -> tuple[int, str | None]:
    """Resolve ``coordinator.cache_refresh_minutes`` (default 1440).

    Returns:
        ``(value, warning_or_None)`` as from ``_positive_int``.
    """
    return _positive_int(
        "coordinator.cache_refresh_minutes", raw, DEFAULT_CACHE_REFRESH_MINUTES
    )


def _dispatch_delay_seconds(raw: object) -> tuple[int, str | None]:
    """Resolve ``coordinator.dispatch_delay_seconds`` (default 15).

    Returns:
        ``(value, warning_or_None)`` as from ``_positive_int``.
    """
    return _positive_int(
        "coordinator.dispatch_delay_seconds", raw, DEFAULT_DISPATCH_DELAY_SECONDS
    )


def _executor_capacity(raw: object) -> tuple[int | None, str | None]:
    """Resolve ``coordinator.executor_capacity``; no default, unknown is None.

    Returns:
        ``(raw, None)`` for a positive int, ``(None, None)`` when unset,
        ``(None, warning)`` otherwise.
    """
    return _positive_int("coordinator.executor_capacity", raw, None)


def _epic_run_lanes(raw: object) -> tuple[int, str | None]:
    """Resolve ``epic_run.lanes`` (default 2).

    Returns:
        ``(value, warning_or_None)`` as from ``_positive_int``.
    """
    return _positive_int("epic_run.lanes", raw, DEFAULT_EPIC_RUN_LANES)


def _epic_run_merge(raw: object) -> tuple[str, str | None]:
    """Resolve ``epic_run.merge``: one of ask, on, off (default ask).

    Returns:
        ``(raw, None)`` for a known mode, ``("ask", None)`` when unset,
        ``("ask", warning)`` otherwise. Matching is case-sensitive.
    """
    if raw is None:
        return DEFAULT_EPIC_RUN_MERGE, None
    if isinstance(raw, str) and raw in EPIC_RUN_MERGE_MODES:
        return raw, None
    return DEFAULT_EPIC_RUN_MERGE, (
        f"Invalid epic_run.merge value '{raw}' "
        f"(must be one of {', '.join(EPIC_RUN_MERGE_MODES)}), "
        f"using default '{DEFAULT_EPIC_RUN_MERGE}'"
    )


READABLE: dict[str, Callable[[object], tuple[object, str | None]]] = {
    "coordinator.executor_capacity": _executor_capacity,
    "coordinator.cache_refresh_minutes": _cache_refresh_minutes,
    "coordinator.dispatch_delay_seconds": _dispatch_delay_seconds,
    "epic_run.lanes": _epic_run_lanes,
    "epic_run.merge": _epic_run_merge,
}
