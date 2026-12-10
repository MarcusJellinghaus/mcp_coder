"""Results of sources, cycles and actions; the engine merges them all one way."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData

from .memory import RowMemory
from .model import Fact, IssueKey, PartKey, RepoName

MemoryUpdate = Callable[[RowMemory], RowMemory]


@dataclass(frozen=True)
class SourceResult:
    """One source run: row facts under the source's name, issues, global facts."""

    facts: Mapping[IssueKey, Fact[Any]] = field(default_factory=dict)
    issues: Mapping[IssueKey, Fact[IssueData]] = field(default_factory=dict)
    removed_issues: frozenset[IssueKey] = frozenset()
    global_facts: Mapping[PartKey[Any], Fact[Any]] = field(default_factory=dict)
    repo_fetched: Mapping[RepoName, datetime] = field(default_factory=dict)
    repo_errors: Mapping[RepoName, str] = field(default_factory=dict)
    memory: Mapping[IssueKey, MemoryUpdate] = field(default_factory=dict)


@dataclass(frozen=True)
class CycleResult:
    """One cycle run; ``rate_limit`` set when the run stopped on a rate limit."""

    facts: Mapping[IssueKey, Fact[Any]] = field(default_factory=dict)
    global_facts: Mapping[PartKey[Any], Fact[Any]] = field(default_factory=dict)
    log_lines: tuple[str, ...] = ()
    refresh: tuple[str, ...] = ()
    memory: Mapping[IssueKey, MemoryUpdate] = field(default_factory=dict)
    issues: Mapping[IssueKey, Fact[IssueData]] = field(default_factory=dict)
    removed_issues: frozenset[IssueKey] = frozenset()
    rate_limit: GitHubRateLimitError | None = None


@dataclass(frozen=True)
class ActionResult:
    """One action run; ``refresh`` maps source name to the full-refresh flag.

    ``force`` maps a source name to the keys its next run re-checks,
    bypassing cached results.
    """

    ok: bool
    message: str = ""
    refresh: Mapping[str, bool] = field(default_factory=dict)
    memory: Mapping[IssueKey, MemoryUpdate] = field(default_factory=dict)
    issues: Mapping[IssueKey, Fact[IssueData]] = field(default_factory=dict)
    removed_issues: frozenset[IssueKey] = frozenset()
    payload: object | None = None
    force: Mapping[str, frozenset[IssueKey]] = field(default_factory=dict)


class RefreshOutcome(Enum):
    """How a requested refresh ended."""

    DONE = "done"
    PAUSED = "paused"
    ERROR = "error"
