"""Repo registry: one immutable ``RepoRef`` per configured repo.

Leaf module: imports nothing from ``hub.core``. Every source maps its own
spelling of a repo through the registry; nothing else converts between the
config.toml section name and ``owner/repo``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import NewType

RepoName = NewType("RepoName", str)


@dataclass(frozen=True)
class RepoRef:
    """One configured repo, as read from its config.toml section."""

    name: RepoName
    full_name: str
    repo_url: str
    executor_job_path: str | None
    order: int
    auto_merge: bool
    update_issue_labels: bool
    post_issue_comments: bool


@dataclass(frozen=True)
class RepoRegistry:
    """Every configured repo, plus the repos whose section has an error."""

    refs: tuple[RepoRef, ...] = ()
    errors: Mapping[RepoName, str] = field(default_factory=dict)

    def by_name(self, name: str) -> RepoRef | None:
        """Return the repo with this config.toml section name."""
        for ref in self.refs:
            if ref.name == name:
                return ref
        return None

    def by_full_name(self, full_name: str) -> RepoRef | None:
        """Return the repo with this ``owner/repo``, compared casefolded."""
        wanted = full_name.casefold()
        for ref in self.refs:
            if ref.full_name.casefold() == wanted:
                return ref
        return None

    def canonical_key(self, full_name: str, number: int) -> tuple[str, int] | None:
        """Return the issue key in the registry's spelling; ``None`` if unknown."""
        ref = self.by_full_name(full_name)
        if ref is None:
            return None
        return (ref.full_name, number)
