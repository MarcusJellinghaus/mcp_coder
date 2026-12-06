"""``sessions`` source: assesses every vscodeclaude session of the shown repos.

Read-only: never applies the assessments and never writes the sessions file.
An unreadable sessions file, a missing ``workspace_base`` and a rate limit
raised inside ``build_assessments`` (its ``GET /user`` lookup) propagate from
``poll``, so the engine keeps the previous facts (and pauses on a rate limit).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.assessment import build_assessments
from mcp_coder.workflows.vscodeclaude.config import load_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.helpers import load_to_be_deleted
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions_strict
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAssessment,
    VSCodeClaudeSession,
)

from ..detection_lock import DETECTION_LOCK
from ..model import Fact, IssueKey, PartKey
from ..results import SourceResult
from ..settings import Settings
from .base import PollContext
from .issue_cache import SESSIONS_SOURCE
from .issue_cache import SOURCE_NAME as ISSUE_CACHE


@dataclass(frozen=True)
class SessionPart:
    """One session of an issue with its assessment and soft-delete flag."""

    session: VSCodeClaudeSession
    assessment: SessionAssessment
    to_be_deleted: bool


SESSIONS: PartKey[tuple[SessionPart, ...]] = PartKey(SESSIONS_SOURCE)
SESSIONS_SUMMARY: PartKey[int] = PartKey("sessions_summary")
"""Session count of the shown repos in the last good run."""


class SessionsSource:
    """Assesses the sessions of the shown repos from the cached issues only."""

    name = SESSIONS_SOURCE
    cost: Literal["local"] = "local"
    interval = timedelta(seconds=10)
    after: tuple[str, ...] = (ISSUE_CACHE,)

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; the Show setting is applied per repo in ``poll``."""
        del settings
        return True

    def poll(self, ctx: PollContext) -> SourceResult:
        """Assess every session of a configured, shown repo.

        Returns:
            ``SESSIONS`` per canonical issue key (2+ parts = duplicate
            sessions) and the ``SESSIONS_SUMMARY`` session count.

        Raises:
            OSError: The sessions file cannot be read.
            ValueError: The sessions file cannot be parsed, or
                ``workspace_base`` is missing or does not exist.
            GitHubRateLimitError: The username lookup hit a rate limit.
        """  # noqa: DOC502 - raised by the G2 calls
        store = load_sessions_strict()
        workspace_base = load_vscodeclaude_config()["workspace_base"]
        shown = {
            ref.full_name
            for ref in ctx.repos.refs
            if ctx.settings.get(f"repos.{ref.name}.show")
        }
        sessions: list[VSCodeClaudeSession] = []
        for session in store["sessions"]:
            ref = ctx.repos.by_full_name(session["repo"])
            if ref is not None and ref.full_name in shown:
                sessions.append(session)
        # A non-empty dict per shown repo: a miss gives unknown facts, no fetch.
        cached: dict[str, dict[int, IssueData]] = {name: {} for name in shown}
        for (repo, number), issue in ctx.snapshot.issues.items():
            if repo in cached:
                cached[repo][number] = issue
        with DETECTION_LOCK:
            assessments = build_assessments(
                sessions,
                cached,
                fetch_missing=False,
                decision_log_level=logging.DEBUG,
            )
        tbd = load_to_be_deleted(workspace_base)
        grouped: dict[IssueKey, list[SessionPart]] = {}
        for session in sessions:
            key = ctx.repos.canonical_key(session["repo"], session["issue_number"])
            if key is None:
                continue
            grouped.setdefault(key, []).append(
                SessionPart(
                    session,
                    assessments[session["folder"]],
                    Path(session["folder"]).name in tbd,
                )
            )
        now = datetime.now(UTC)
        global_facts: dict[PartKey[Any], Fact[Any]] = {
            SESSIONS_SUMMARY: Fact(len(sessions), now)
        }
        return SourceResult(
            facts={key: Fact(tuple(parts), now) for key, parts in grouped.items()},
            global_facts=global_facts,
        )
