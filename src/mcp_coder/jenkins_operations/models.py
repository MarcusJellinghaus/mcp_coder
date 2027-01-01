"""Data models for Jenkins job operations.

This module provides dataclasses for representing Jenkins job status,
executor and queue information (ExecutorSummary) and recent builds (BuildInfo).

Example:
    >>> status = JobStatus(status="SUCCESS", build_number=42,
    ...                    duration_ms=1234, url="https://jenkins.example.com/job/test/42")
    >>> print(status)
    Job #42: SUCCESS (1234ms)

    >>> ExecutorSummary(busy=2, total=4, queued=1, queued_labels=("r - #5 - implement",))
    ExecutorSummary(busy=2, total=4, queued=1, queued_labels=('r - #5 - implement',))
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class JobStatus:
    """Represents the status of a Jenkins job.

    Attributes:
        status: Job state - "queued", "running", "SUCCESS", "FAILURE", "ABORTED", "UNSTABLE"
        build_number: Build number once job starts (None if still queued)
        duration_ms: Duration in milliseconds (None until job completes)
        url: Jenkins job URL from API (None if not available)

    Example:
        >>> # Queued job
        >>> status = JobStatus(status="queued", build_number=None, duration_ms=None, url=None)
        >>> print(status)
        Job queued

        >>> # Running job
        >>> status = JobStatus(status="running", build_number=42, duration_ms=None,
        ...                    url="https://jenkins.example.com/job/test/42")
        >>> print(status)
        Job #42: running

        >>> # Completed job
        >>> status = JobStatus(status="SUCCESS", build_number=42, duration_ms=1234,
        ...                    url="https://jenkins.example.com/job/test/42")
        >>> print(status)
        Job #42: SUCCESS (1234ms)
    """

    status: str
    build_number: int | None
    duration_ms: int | None
    url: str | None

    def __str__(self) -> str:
        """Return human-readable job status.

        Returns:
            Formatted string representation of job status
        """
        if self.status == "queued":
            return "Job queued"

        if self.build_number is not None:
            result = f"Job #{self.build_number}: {self.status}"
            if self.duration_ms is not None:
                result += f" ({self.duration_ms}ms)"
            return result

        return self.status


@dataclass(frozen=True)
class OfflineNode:
    """A Jenkins agent that is offline.

    Attributes:
        name: Jenkins displayName of the node
        temporarily: Marked offline in Jenkins (``temporarilyOffline``), by a
            person or a node monitor
        reason: Jenkins ``offlineCauseReason``, else
            ``offlineCause.description``, "" without either
    """

    name: str
    temporarily: bool
    reason: str


@dataclass(frozen=True)
class ExecutorSummary:
    """Executors and queue of the whole Jenkins server.

    Attributes:
        busy: Busy executors
        total: All executors
        queued: Queue items with build parameters (a parameterless
            PlaceholderTask of a build waiting for an agent is not counted)
        queued_labels: The LABEL parameter of each counted item that has one
        offline_nodes: Offline nodes other than the built-in node, in Jenkins
            order
    """

    busy: int
    total: int
    queued: int
    queued_labels: tuple[str, ...] = ()
    offline_nodes: tuple[OfflineNode, ...] = ()


@dataclass(frozen=True)
class BuildInfo:
    """A single Jenkins build, as listed across jobs.

    Attributes:
        job_path: Jenkins fullName, e.g. "Windows-Agents/CD/Rebuild-mcp-coder-dev"
        folder: Full folder path from the root, "" at top level
        job_name: Last path segment (multibranch branch names stay URL-encoded)
        number: Build number
        status: One of builds.VALID_STATUSES
        timestamp: Build start time, timezone-aware UTC
        duration_ms: Duration in milliseconds (None while running or unknown)
        url: Build URL on the configured server, ``<base_url>/job/.../<number>/``
            (not the one Jenkins reports, which can name ``localhost``)
        display_name: Jenkins displayName ("#<number>" unless the build set one)
        label: The ``LABEL`` build parameter; set only by the overview query,
            None without one
    """

    job_path: str
    folder: str
    job_name: str
    number: int
    status: str
    timestamp: datetime
    duration_ms: int | None
    url: str
    display_name: str = ""
    label: str | None = None
