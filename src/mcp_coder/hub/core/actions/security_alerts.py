"""Security alerts… (View menu): the dialog's input.

``security_alerts_dialog`` is global, like ``extra_labels_dialog``: it builds
the dialog's table rows from the snapshot's ``REPO_ALERTS`` fact. No GitHub
call; the dialog's Refresh goes through the engine.
"""

from __future__ import annotations

from dataclasses import dataclass

from mcp_coder.mcp_workspace_github import RepoAlertKind, RepoIdentifier
from mcp_coder.workflows.pr_health.repo_alerts import (
    KIND_NAMES,
    KINDS,
    parse_fetched_at,
)

from ..footer.base import hhmm
from ..model import HubSnapshot, RowView
from ..repos import RepoRegistry
from ..results import ActionResult
from ..sources.repo_alerts import ACTION_ID, REPO_ALERTS, RepoAlertsEntry
from .base import Action, ActionContext
from .menu import _always

_TAB_PATHS: dict[str, str] = {
    "dependabot": "dependabot",
    "secret_scanning": "secret-scanning",
    "code_scanning": "code-scanning",
}
"""Path below ``<repo>/security/`` of each kind's Security tab."""


@dataclass(frozen=True)
class AlertRow:
    """One row of the Security alerts table."""

    repo: str
    """``<repo> (checked HH:MM)``; the bare name when never read."""
    kind: str
    """``KIND_NAMES`` value; ``""`` for a repo-level row."""
    severity: str
    """GitHub's severity string; ``""`` when none."""
    title: str
    url: str
    """Link a double-click opens; ``""`` when none."""
    tooltip: str
    """The title, plus the URL when set."""


@dataclass(frozen=True)
class SecurityAlertsPayload:
    """What the Security alerts dialog shows."""

    rows: tuple[AlertRow, ...]
    refresh_error: str | None
    """``Fact.error`` of ``REPO_ALERTS``: the last refresh failed as a whole."""
    not_read: bool = False
    """No read succeeded yet: empty rows then do not mean "no alerts"."""


def _row(
    repo: str, kind: str, title: str, *, severity: str = "", url: str = ""
) -> AlertRow:
    tooltip = f"{title}\n{url}" if url else title
    return AlertRow(repo, kind, severity, title, url, tooltip)


def _repo_text(name: str, entry: RepoAlertsEntry) -> str:
    """Return ``<name> (checked HH:MM)``, or ``name`` without a read time."""
    if entry.alerts is None:
        return name
    when = parse_fetched_at(entry.alerts["fetched_at"])
    return f"{name} (checked {hhmm(when)})" if when is not None else name


def repo_rows(name: str, https_url: str, entry: RepoAlertsEntry) -> list[AlertRow]:
    """Return the table rows of one repo.

    A refresh error comes first and the previous alerts stay listed. An
    unreadable kind is one ``not readable`` row, never a count of 0. Alerts
    beyond the stored items are one ``+N more`` row linking the kind's
    Security tab of ``https_url``.

    Returns:
        The rows, in kind order.
    """
    repo = _repo_text(name, entry)
    rows: list[AlertRow] = []
    if entry.error:
        rows.append(_row(repo, "", f"refresh failed: {entry.error}"))
    if entry.alerts is None:
        return rows
    by_kind: dict[str, RepoAlertKind] = {
        "dependabot": entry.alerts["dependabot"],
        "secret_scanning": entry.alerts["secret_scanning"],
        "code_scanning": entry.alerts["code_scanning"],
    }
    for kind in KINDS:
        alerts = by_kind[kind]
        kind_name = KIND_NAMES[kind]
        if alerts["unavailable"]:
            rows.append(_row(repo, kind_name, f"not readable: {alerts['unavailable']}"))
            continue
        rows.extend(
            _row(
                repo,
                kind_name,
                item["title"],
                severity=item["severity"] or "",
                url=item["url"],
            )
            for item in alerts["items"]
        )
        more = alerts["count"] - len(alerts["items"])
        if more > 0:
            plus = "+" if alerts["truncated"] else ""
            url = f"{https_url}/security/{_TAB_PATHS[kind]}" if https_url else ""
            rows.append(_row(repo, kind_name, f"+{more}{plus} more", url=url))
    return rows


def security_alerts_payload(
    snapshot: HubSnapshot, registry: RepoRegistry
) -> SecurityAlertsPayload:
    """Return the dialog's rows for the shown repos, in ``snapshot.repos`` order.

    Returns:
        Empty rows and ``not_read`` when the source has not published yet.
    """
    fact = snapshot.global_facts.get(REPO_ALERTS)
    not_read = fact is None or fact.value is None
    entries = {} if fact is None or fact.value is None else fact.value
    rows: list[AlertRow] = []
    for name in snapshot.repos:
        entry = entries.get(name)
        if entry is None:
            continue
        ref = registry.by_name(name)
        base = RepoIdentifier.from_repo_url(ref.repo_url).https_url if ref else ""
        rows.extend(repo_rows(name, base, entry))
    return SecurityAlertsPayload(
        rows=tuple(rows),
        refresh_error=fact.error if fact is not None else None,
        not_read=not_read,
    )


def _security_alerts_dialog(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the Security alerts dialog's input; changes nothing.

    Returns:
        An ok result whose payload is a ``SecurityAlertsPayload``.
    """
    del row
    return ActionResult(
        ok=True, payload=security_alerts_payload(ctx.snapshot, ctx.registry)
    )


SECURITY_ALERTS_DIALOG = Action(
    id=ACTION_ID,
    label="Security alerts…",
    order=66,
    scope="global",
    applies=_always,
    run=_security_alerts_dialog,
)
