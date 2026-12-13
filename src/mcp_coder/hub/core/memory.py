"""Engine-owned per-issue memory; lost on restart and harmless to lose."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mcp_coder.jenkins_operations.models import BuildInfo

BuildKey = tuple[str, int]


@dataclass(frozen=True)
class PendingLabel:
    """A status label a finished build logged, overlaying the cached labels."""

    label: str
    build: BuildKey | None = None
    build_end: datetime | None = None


@dataclass(frozen=True)
class RowMemory:
    """Per-issue memory written only by the engine."""

    status_first_seen_at: tuple[str | None, datetime] | None = None
    pending_label: PendingLabel | None = None
    refreshed_at: datetime | None = None
    last_build: BuildInfo | None = None
    busy: str | None = None
    seen_active_open: bool = False
    """This hub run saw the issue open and picked by ``active``.

    Dismiss / Clear reset it.
    """
    last_pr_number: int | None = None
    """Last open PR number ``pr_health`` reported; never cleared."""
    pr_unchanged_since: datetime | None = None
    """Since when ``pr_health`` has reported the same ``PrHealth`` for this key (issue or PR row)."""
