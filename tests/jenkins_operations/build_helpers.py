"""Shared BuildInfo helper for the tests of the Jenkins watch helpers.

A plain module, no tests: tests under tests/jenkins_operations/ import it
instead of a tests.jenkins_tools module.
"""

from datetime import UTC, datetime

from mcp_coder.jenkins_operations.models import BuildInfo

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
JOB = "Windows-Agents/Executor"


def watch_build(
    number: int,
    status: str = "success",
    name: str | None = None,
    duration_ms: int | None = None,
) -> BuildInfo:
    """A BuildInfo of JOB started at NOW; name defaults to "repo - #43 - implement - #<number>"."""
    if name is None:
        name = f"repo - #43 - implement - #{number}"
    folder, _, job_name = JOB.rpartition("/")
    return BuildInfo(
        job_path=JOB,
        folder=folder,
        job_name=job_name,
        number=number,
        status=status,
        timestamp=NOW,
        duration_ms=duration_ms,
        url="",
        display_name=name,
    )
