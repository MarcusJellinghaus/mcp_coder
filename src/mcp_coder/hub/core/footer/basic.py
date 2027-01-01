"""H1a footer segments: last fetch per repo, the engine state and the settings notice.

``settings_notice`` shows when ``hub.json`` was unreadable at start (restored
from ``hub.json.bak`` or defaults loaded); it stays until the next restart.
``kept_merged`` counts the scope rows kept because they were merged during
this hub run, including rows the Show toggles hide.
Times are shown in local time.
"""

from __future__ import annotations

from ..model import CONFIG_ERROR_ACTION, Attention, FooterItem, HubSnapshot
from ..rows.merged import is_kept_merged
from .base import FooterSegment, hhmm
from .rate_limit import resource_lines


def render_last_fetch(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the oldest fetch time; the tooltip lists every repo.

    Returns:
        ``Last fetch HH:MM`` (``never`` when no repo was fetched yet), red when
        a repo has an error, yellow when one is stale; ``None`` without repos.
    """
    if not snapshot.repos:
        return None
    lines: list[str] = []
    for name, state in snapshot.repos.items():
        when = hhmm(state.last_fetched) if state.last_fetched else "never"
        line = f"{name}: {when}"
        if state.stale:
            line += " (stale)"
        if state.error:
            line += f" — {state.error}"
        lines.append(line)
    states = snapshot.repos.values()
    if any(state.error for state in states):
        attention = Attention.RED
    elif any(state.stale for state in states):
        attention = Attention.YELLOW
    else:
        attention = Attention.NONE
    fetched = [state.last_fetched for state in states if state.last_fetched]
    summary = hhmm(min(fetched)) if fetched else "never"
    return FooterItem(f"Last fetch {summary}", "\n".join(lines), attention)


def render_engine_state(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the most severe engine problem.

    Returns:
        The config error with its file and line (dark red, a click shows the
        message), else the rate-limit pause (red, tooltip with the
        per-resource budget lines), else the failing sources (yellow);
        ``None`` when the engine is healthy.
    """
    problem = snapshot.config_error
    if problem is not None:
        text = f"config error: {problem.file.name}"
        if problem.line is not None:
            text += f" line {problem.line}"
        return FooterItem(
            text,
            f"{problem.message}\n\nClick for details",
            Attention.DARK_RED,
            action=CONFIG_ERROR_ACTION,
        )
    if snapshot.paused_until is not None:
        until = hhmm(snapshot.paused_until)
        tooltip = "\n".join(
            [
                f"GitHub rate limit: GitHub sources and cycles resume at {until}",
                *resource_lines(snapshot),
            ]
        )
        return FooterItem(f"GitHub paused until {until}", tooltip, Attention.RED)
    errors = [
        f"{name}: {state.last_error}"
        for name, state in snapshot.sources.items()
        if state.last_error is not None
    ]
    if errors:
        return FooterItem(
            f"{len(errors)} source error(s)", "\n".join(errors), Attention.YELLOW
        )
    return None


def render_settings_notice(snapshot: HubSnapshot) -> FooterItem | None:
    """Render why the hub settings did not come from a readable ``hub.json``.

    Returns:
        The restored / defaults notice (yellow, tooltip with the file details);
        ``None`` when the settings loaded normally.
    """
    problem = snapshot.settings_problem
    if problem is None:
        return None
    return FooterItem(problem.text(), problem.details(), Attention.YELLOW)


def render_kept_merged(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the number of rows kept because they were merged during this run.

    Counts ``scope_rows``, so rows hidden by the Show toggles still count.

    Returns:
        ``merged: N`` with a tooltip naming View → Clear merged rows; ``None``
        when no scope row is kept.
    """
    count = sum(1 for row in snapshot.scope_rows if is_kept_merged(row))
    if count == 0:
        return None
    return FooterItem(
        f"merged: {count}",
        "Issues merged during this hub run — View → Clear merged rows removes them",
    )


LAST_FETCH = FooterSegment("last_fetch", 10, render_last_fetch, "left")
ENGINE_STATE = FooterSegment("engine_state", 20, render_engine_state, "left")
SETTINGS_NOTICE = FooterSegment("settings_notice", 25, render_settings_notice, "left")
KEPT_MERGED_SEGMENT = FooterSegment("kept_merged", 32, render_kept_merged, "left")
