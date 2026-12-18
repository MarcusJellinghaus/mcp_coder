"""Shared summary of a repository's open security alerts.

Pure: no GitHub call, no logging. Used by the hub (footer segment, dialog) and
the coordinator (change-detected log lines). Verdicts come from each kind's
``severity_counts`` over the whole first page, never from the few stored
``items``. Severity keys are GitHub's strings, unnormalised.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from ...mcp_workspace_github import RepoAlertKind, RepoAlerts

KINDS: tuple[str, ...] = ("dependabot", "secret_scanning", "code_scanning")

KIND_NAMES: dict[str, str] = {
    "dependabot": "Dependabot",
    "secret_scanning": "secret",
    "code_scanning": "code scanning",
}

SEVERITY_ORDER: tuple[str, ...] = (
    "critical",
    "high",
    "medium",
    "moderate",
    "low",
    "error",
    "warning",
    "note",
    "none",
)

_RED_SEVERITIES = ("critical", "high")


def severity_rank(severity: str | None) -> int:
    """Return the sort rank of a severity; unknown and ``None`` sort last."""
    if severity in SEVERITY_ORDER:
        return SEVERITY_ORDER.index(severity)
    return len(SEVERITY_ORDER)


@dataclass(frozen=True)
class KindSummary:
    """Open alerts of one kind: count, truncation, severities, readability."""

    kind: str
    count: int
    truncated: bool
    severity_counts: Mapping[str, int]
    unavailable: str | None

    @property
    def count_text(self) -> str:
        """Count as shown: ``100+`` when another page exists."""
        return f"{self.count}+" if self.truncated else str(self.count)


@dataclass(frozen=True)
class AlertsSummary:
    """Summary of a repository's open security alerts.

    ``total`` sums readable kinds only. ``worst_rank`` is 0 when secret alerts
    are open, else the best ``severity_rank`` with a non-zero count, and
    ``len(SEVERITY_ORDER)`` when there is none. ``signature`` covers per kind
    the count, truncation, severity counts and readability — not
    ``fetched_at`` nor items — so it changes only when the alerts do.
    """

    kinds: tuple[KindSummary, ...]
    total: int
    truncated: bool
    red: bool
    worst_rank: int
    unreadable: Mapping[str, str]
    signature: str

    @property
    def total_text(self) -> str:
        """Total as shown: ends with ``+`` when any kind is truncated."""
        return f"{self.total}+" if self.truncated else str(self.total)


def summarize(alerts: RepoAlerts) -> AlertsSummary:
    """Summarize one repository's alerts for display and change detection.

    Returns:
        Counts, verdict, unreadable kinds and change signature of ``alerts``.
    """
    by_kind: dict[str, RepoAlertKind] = {
        "dependabot": alerts["dependabot"],
        "secret_scanning": alerts["secret_scanning"],
        "code_scanning": alerts["code_scanning"],
    }
    kinds = tuple(
        KindSummary(
            kind=kind,
            count=by_kind[kind]["count"],
            truncated=by_kind[kind]["truncated"],
            severity_counts=dict(by_kind[kind].get("severity_counts") or {}),
            unavailable=by_kind[kind]["unavailable"],
        )
        for kind in KINDS
    )
    readable = [k for k in kinds if k.unavailable is None]
    secret_count = sum(k.count for k in readable if k.kind == "secret_scanning")
    red = secret_count > 0 or any(
        k.severity_counts.get(severity, 0) > 0
        for k in readable
        for severity in _RED_SEVERITIES
    )
    if secret_count > 0:
        worst_rank = 0
    else:
        worst_rank = min(
            (
                severity_rank(severity)
                for k in readable
                for severity, n in k.severity_counts.items()
                if n > 0
            ),
            default=len(SEVERITY_ORDER),
        )
    signature = json.dumps(
        [
            [
                k.kind,
                k.count,
                k.truncated,
                dict(sorted(k.severity_counts.items())),
                k.unavailable is None,
            ]
            for k in kinds
        ]
    )
    return AlertsSummary(
        kinds=kinds,
        total=sum(k.count for k in readable),
        truncated=any(k.truncated for k in readable),
        red=red,
        worst_rank=worst_rank,
        unreadable={k.kind: k.unavailable for k in kinds if k.unavailable is not None},
        signature=signature,
    )


def _severity_text(kind: KindSummary) -> str:
    """Return ``(2 medium, 1 note)``, worst first; ``""`` without severities."""
    if kind.kind == "secret_scanning":
        return ""
    parts = [
        f"{n} {severity}"
        for severity, n in sorted(
            kind.severity_counts.items(),
            key=lambda pair: (severity_rank(pair[0]), pair[0]),
        )
        if n > 0
    ]
    return f" ({', '.join(parts)})" if parts else ""


def alerts_line(summary: AlertsSummary) -> str:
    """Return e.g. ``2 Dependabot (1 high), 1 secret``; kinds without alerts left out."""
    return ", ".join(
        f"{k.count_text} {KIND_NAMES[k.kind]}{_severity_text(k)}"
        for k in summary.kinds
        if k.unavailable is None and k.count > 0
    )


def unreadable_line(summary: AlertsSummary) -> str:
    """Return e.g. ``not readable: secret (403: ...)``; ``""`` when all readable."""
    if not summary.unreadable:
        return ""
    parts = [
        f"{KIND_NAMES[kind]} ({reason})" for kind, reason in summary.unreadable.items()
    ]
    return "not readable: " + ", ".join(parts)


def parse_fetched_at(text: str) -> datetime | None:
    """Parse a ``fetched_at`` ISO timestamp.

    Returns:
        The timestamp, or ``None`` when ``text`` is not an ISO timestamp.
    """
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None
