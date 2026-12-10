"""Pure staleness rules: which fact parts are older than their source allows.

Facts are stored per producer, so a part's interval is its producer's current
(policy) interval: ``launch_preview`` and ``me`` are global facts of
``issue_cache`` and go stale by its interval.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any

from mcp_coder.mcp_workspace_github import IssueData

from .model import ISSUE, Fact, PartKey
from .sources.issue_cache import LAUNCH_PREVIEW
from .sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from .sources.sessions import SESSIONS_SUMMARY

STALE_FACTOR = 3
"""A part is stale when older than this many intervals of its source."""

STATUS_ROWS_NAME = "status_rows"
"""Part name of the engine-derived ``STATUS_ROWS`` global fact."""


def is_stale(fact: Fact[Any], interval: timedelta | None, now: datetime) -> bool:
    """Return whether the fact is stale.

    Returns:
        ``True`` when the fact carries an error, or when it is older than
        ``STALE_FACTOR`` × ``interval``; never by age without an interval
        (paused by the policy) or without a read time.
    """
    if fact.error is not None:
        return True
    if interval is None or fact.fetched_at is None:
        return False
    return now - fact.fetched_at > STALE_FACTOR * interval


def next_stale_at(
    facts: Iterable[tuple[str, Fact[Any]]],
    intervals: Mapping[str, timedelta | None],
    now: datetime,
) -> datetime | None:
    """Return when the first of ``facts`` turns stale by age.

    ``facts`` pairs each fact with its producer name. Facts with an error
    (already stale), without a read time or without an interval never turn
    stale by age and are skipped.

    Returns:
        The earliest ``fetched_at + STALE_FACTOR × interval`` after ``now``;
        ``None`` when there is none.
    """
    candidates = (
        fact.fetched_at + STALE_FACTOR * interval
        for producer, fact in facts
        if fact.error is None
        and fact.fetched_at is not None
        and (interval := intervals.get(producer)) is not None
    )
    return min((when for when in candidates if when > now), default=None)


def global_stale(
    global_facts: Mapping[str, Mapping[PartKey[Any], Fact[Any]]],
    intervals: Mapping[str, timedelta | None],
    now: datetime,
) -> frozenset[str]:
    """Return the names of the stale global parts.

    ``status_rows`` is stale exactly when ``sessions_summary`` or
    ``launch_preview`` is.

    Returns:
        The stale part names, each judged by its producer's interval.
    """
    names = {
        key.name
        for producer, facts in global_facts.items()
        for key, fact in facts.items()
        if is_stale(fact, intervals.get(producer), now)
    }
    if names & {SESSIONS_SUMMARY.name, LAUNCH_PREVIEW.name}:
        names.add(STATUS_ROWS_NAME)
    return frozenset(names)


def row_stale(
    issue: Fact[IssueData],
    parts: Mapping[str, Fact[Any]],
    global_names: frozenset[str],
    intervals: Mapping[str, timedelta | None],
    now: datetime,
) -> frozenset[str]:
    """Return the stale part names of one row.

    ``parts`` maps producer name (= row part name) to the row's fact.

    Returns:
        ``issue`` when the issue fact is stale by ``issue_cache``'s interval,
        every stale row part, and ``global_names``.
    """
    names = {
        name for name, fact in parts.items() if is_stale(fact, intervals.get(name), now)
    }
    if is_stale(issue, intervals.get(ISSUE_CACHE), now):
        names.add(ISSUE)
    return frozenset(names) | global_names
