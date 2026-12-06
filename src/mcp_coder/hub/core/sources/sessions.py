"""``sessions`` source: its parts (the source itself is added later)."""

from __future__ import annotations

from dataclasses import dataclass

from mcp_coder.workflows.vscodeclaude.types import (
    SessionAssessment,
    VSCodeClaudeSession,
)

from ..model import PartKey


@dataclass(frozen=True)
class SessionPart:
    """One session of an issue with its assessment and soft-delete flag."""

    session: VSCodeClaudeSession
    assessment: SessionAssessment
    to_be_deleted: bool


SESSIONS: PartKey[tuple[SessionPart, ...]] = PartKey("sessions")
SESSIONS_SUMMARY: PartKey[int] = PartKey("sessions_summary")
"""Session count of the last good run."""
