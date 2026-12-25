"""GitHub budget state of ``coordinator --all`` runs, and the skip decision.

Each scheduled run is a new process, so the last run's GitHub budget and an
active rate-limit pause are kept in ``<app data>/coordinator_budget.json``.
The next run reads them and skips while the budget asks for a longer interval
(the hub's ``stretch_factor`` tiers applied to the one-minute schedule) or
while the pause lasts. A missing or broken file means a normal run.
"""

import json
import logging
from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from ...mcp_workspace_github import GitHubRateLimitError, RateLimitStatus
from ...utils.fs import write_text
from ...utils.user_app_data import get_user_app_data_dir
from ...workflow_utils.rate_budget import (
    COUNTED_RESOURCES,
    RATE_LIMIT_PAUSE,
    as_utc,
    lowest_ratio,
    stretch_factor,
)

logger = logging.getLogger(__name__)

STATE_FILE_NAME = "coordinator_budget.json"

MAX_AHEAD = timedelta(minutes=65)
"""A reset or pause further ahead than this cannot come from GitHub: broken file."""

BASE_INTERVAL = timedelta(minutes=1)
"""Schedule of the coordinator job."""

JITTER = timedelta(seconds=30)
"""Schedule jitter that must not cost an extra skipped run."""

PAUSE_REASON = "GitHub rate limit pause"


class BudgetState(NamedTuple):
    """Budget and pause saved by the last ``coordinator --all`` run."""

    started_at: datetime
    """UTC-aware start of the last saved run."""
    records: Mapping[str, RateLimitStatus]
    """Last known budget per counted resource."""
    paused_until: datetime | None
    """UTC-aware end of the rate-limit pause, if one was hit."""


def budget_state_path() -> Path:
    """Return the path of the coordinator's budget state file."""
    return get_user_app_data_dir("mcp_coder") / STATE_FILE_NAME


def _parse_time(value: Any) -> datetime:
    """Parse an ISO time; a naive time is taken as UTC.

    Returns:
        The time in UTC.

    Raises:
        TypeError: If ``value`` is not a string.
    """
    if not isinstance(value, str):
        raise TypeError(f"expected an ISO time string, got {type(value).__name__}")
    return as_utc(datetime.fromisoformat(value))


def _parse_int(value: Any) -> int:
    """Return ``value`` if it is an int (not a bool).

    ``RateLimitStatus`` does not validate; a str, float or null would only
    fail later, in the skip decision.

    Raises:
        TypeError: If ``value`` is not an int.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"expected an int, got {type(value).__name__}")
    return value


def _parse_record(data: Any) -> RateLimitStatus:
    """Build a ``RateLimitStatus`` from its JSON object.

    Returns:
        The record, with UTC-aware times.

    Raises:
        TypeError: If ``data`` is not an object.
    """
    if not isinstance(data, dict):
        raise TypeError("record is not an object")
    return RateLimitStatus(
        limit=_parse_int(data["limit"]),
        remaining=_parse_int(data["remaining"]),
        used=_parse_int(data["used"]),
        reset_at=_parse_time(data["reset_at"]),
        observed_at=_parse_time(data["observed_at"]),
    )


def _parse_state(data: Any) -> BudgetState:
    """Build a ``BudgetState`` from the file's JSON.

    Returns:
        The state, holding only counted resources.

    Raises:
        TypeError: If the top level or ``records`` is not an object.
    """
    if not isinstance(data, dict):
        raise TypeError("state is not an object")
    raw_records = data["records"]
    if not isinstance(raw_records, dict):
        raise TypeError("records is not an object")
    paused_raw = data["paused_until"]
    return BudgetState(
        started_at=_parse_time(data["started_at"]),
        records={
            name: _parse_record(raw_records[name])
            for name in COUNTED_RESOURCES
            if name in raw_records
        },
        paused_until=None if paused_raw is None else _parse_time(paused_raw),
    )


def load_budget_state(path: Path, now: datetime) -> BudgetState | None:
    """Read the state file; a missing, broken or impossible one reads as ``None``.

    Impossible: a start after ``now``, or a reset / ``paused_until`` more
    than ``MAX_AHEAD`` after ``now``.

    Returns:
        The saved state, or ``None`` for a normal run.
    """
    try:
        state = _parse_state(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    latest = now + MAX_AHEAD
    if state.started_at > now:
        return None
    if state.paused_until is not None and state.paused_until > latest:
        return None
    if any(record.reset_at > latest for record in state.records.values()):
        return None
    return state


def skip_until(state: BudgetState | None, now: datetime) -> tuple[str, datetime] | None:
    """Decide whether this run is skipped, and until when.

    The run is skipped while the pause lasts, below 5 % until the lowest
    resource's reset, and with a stretch factor above 1 until the last start
    plus that many schedule intervals (minus ``JITTER``). The latest of the
    times that apply wins.

    Returns:
        ``(reason, next_run)`` to skip; ``None`` to run.
    """
    if state is None:
        return None
    times: list[datetime] = []
    reason: str | None = None
    if state.paused_until is not None and state.paused_until > now:
        times.append(state.paused_until)
        reason = PAUSE_REASON
    low = lowest_ratio(state.records, now)
    if low is not None:
        name, current = low
        factor = stretch_factor(state.records, now)
        budget_time: datetime | None = None
        if factor is None:
            budget_time = current.reset_at
        elif factor > 1 and now - state.started_at < factor * BASE_INTERVAL - JITTER:
            budget_time = state.started_at + factor * BASE_INTERVAL
        if budget_time is not None:
            times.append(budget_time)
            reason = (
                reason
                or f"GitHub budget low ({name} {current.remaining}/{current.limit})"
            )
    if not times or reason is None:
        return None
    return reason, max(times)


def _record_json(status: RateLimitStatus) -> dict[str, Any]:
    return {
        "limit": status.limit,
        "remaining": status.remaining,
        "used": status.used,
        "reset_at": as_utc(status.reset_at).isoformat(),
        "observed_at": as_utc(status.observed_at).isoformat(),
    }


def save_run_budget(
    path: Path,
    *,
    started_at: datetime,
    seen: Mapping[str, RateLimitStatus],
    rate_limit: GitHubRateLimitError | None,
    now: datetime,
) -> None:
    """Save the budget and pause this run saw; never raises for file errors.

    Writes only if the run saw a counted resource or hit a rate limit.
    Unexpired records of resources this run did not see are kept, and of
    the old active pause and the new one the later is kept.

    Args:
        path: State file.
        started_at: Start of this run.
        seen: Budget records this run observed, by resource name.
        rate_limit: The rate limit this run hit, if any.
        now: Current time.
    """
    records = {name: seen[name] for name in COUNTED_RESOURCES if name in seen}
    if not records and rate_limit is None:
        return
    old = load_budget_state(path, now)
    paused_until: datetime | None = None
    if rate_limit is not None:
        paused_until = (
            as_utc(rate_limit.reset_at)
            if rate_limit.reset_at is not None
            else now + RATE_LIMIT_PAUSE
        )
    if old is not None:
        for name, record in old.records.items():
            if name not in records and record.reset_at > now:
                records[name] = record
        if old.paused_until is not None and old.paused_until > now:
            paused_until = max(old.paused_until, paused_until or old.paused_until)
    data = {
        "started_at": as_utc(started_at).isoformat(),
        "paused_until": None if paused_until is None else paused_until.isoformat(),
        "records": {name: _record_json(record) for name, record in records.items()},
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text(path, json.dumps(data, indent=2, sort_keys=True) + "\n")
    except OSError as exc:
        logger.info("Coordinator budget state not saved to %s: %s", path, exc)
