"""``issue_cache`` source: its global parts (the source itself is added later)."""

from __future__ import annotations

from dataclasses import dataclass

from mcp_coder.mcp_workspace_github import IssueData

from ..model import IssueKey, PartKey

SOURCE_NAME = "issue_cache"


@dataclass(frozen=True)
class LaunchPreview:
    """Launchable issues without a session, as the pre-assess pass needs them."""

    eligible: tuple[tuple[str, IssueData], ...] = ()
    needs_branch: frozenset[IssueKey] = frozenset()
    untrusted: frozenset[IssueKey] = frozenset()


LAUNCH_PREVIEW: PartKey[LaunchPreview] = PartKey("launch_preview")
ME: PartKey[str] = PartKey("me")
