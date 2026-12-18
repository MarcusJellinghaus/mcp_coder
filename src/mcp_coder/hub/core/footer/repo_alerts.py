"""``repo_alerts`` footer segment: open security alerts across the shown repos.

Colour and severity text come from each kind's ``severity_counts`` (through
``summarize``), never from the stored items. A click opens the Security alerts
dialog. Imports ``ACTION_ID`` from the source, not from ``actions``, which
imports ``footer.base`` itself.
"""

from __future__ import annotations

from datetime import datetime

from mcp_coder.workflows.pr_health.repo_alerts import (
    AlertsSummary,
    alerts_line,
    parse_fetched_at,
    summarize,
    unreadable_line,
)

from ..model import Attention, FooterItem, HubSnapshot, RepoName
from ..sources.repo_alerts import ACTION_ID, REPO_ALERTS
from .base import FooterSegment, hhmm

MAX_TOOLTIP_REPOS = 10
"""Repos listed in the tooltip; the rest are one ``+ K more repos`` line."""


def _plural(count: int, word: str) -> str:
    return word if count == 1 else f"{word}s"


def _tooltip_line(name: RepoName, summary: AlertsSummary) -> str:
    """Return ``name: <alerts>[; not readable: …]``."""
    parts = [part for part in (alerts_line(summary), unreadable_line(summary)) if part]
    return f"{name}: {'; '.join(parts)}"


def render_repo_alerts(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the open security alerts of the shown repos.

    Unreadable kinds are noted in the tooltip but never colour the item nor
    show it on their own.

    Returns:
        ``🛡 N alerts in M repos`` (``N+`` when a kind is truncated), red when
        a repo has a critical / high alert or a secret, else yellow; ``None``
        when no shown repo has an open alert.
    """
    fact = snapshot.global_facts.get(REPO_ALERTS)
    if fact is None or not fact.value:
        return None
    repos: list[tuple[RepoName, AlertsSummary, datetime | None]] = []
    for name, entry in fact.value.items():
        if name not in snapshot.repos or entry.alerts is None:
            continue
        repos.append(
            (
                name,
                summarize(entry.alerts),
                parse_fetched_at(entry.alerts["fetched_at"]),
            )
        )
    with_alerts = [summary for _, summary, _ in repos if summary.total]
    if not with_alerts:
        return None
    total = sum(summary.total for summary in with_alerts)
    plus = "+" if any(summary.truncated for summary in with_alerts) else ""
    count = len(with_alerts)
    noun = "alerts" if plus else _plural(total, "alert")
    text = f"🛡 {total}{plus} {noun} in {count} {_plural(count, 'repo')}"
    attention = (
        Attention.RED
        if any(summary.red for summary in with_alerts)
        else Attention.YELLOW
    )
    listed = sorted(
        (
            (name, summary)
            for name, summary, _ in repos
            if summary.total or summary.unreadable
        ),
        key=lambda pair: (not pair[1].red, pair[1].worst_rank, -pair[1].total),
    )
    lines = [
        _tooltip_line(name, summary) for name, summary in listed[:MAX_TOOLTIP_REPOS]
    ]
    more = len(listed) - MAX_TOOLTIP_REPOS
    if more > 0:
        lines.append(f"+ {more} more {_plural(more, 'repo')}")
    fetched = [when for _, _, when in repos if when is not None]
    if fetched:
        lines.append(f"checked {hhmm(min(fetched))}")
    lines.append("click for the list")
    return FooterItem(text, "\n".join(lines), attention)


REPO_ALERTS_SEGMENT = FooterSegment(
    "repo_alerts", 33, render_repo_alerts, "left", action=ACTION_ID
)
