"""Conventions of the Executor job, shared by the coordinator and the Jenkins tools.

The coordinator passes a LABEL of the form ``<repo> - <identifier> - <action>``
(see build_jenkins_label); the Executor job (outside this repo) appends
`` - #<build>`` to form the build's display name. Until it does, the build keeps
the Jenkins default name ``#<build>`` (see is_unnamed).

The command templates echo SECTION_START_MARKER before the mcp-coder command
(Windows template only) and SECTION_END_MARKER after it, so the console log
section of the command can be found.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, NamedTuple

from ..utils.log_utils import OUTPUT
from .models import BuildInfo

if TYPE_CHECKING:
    # Runtime import would be circular: client -> builds -> executor -> client.
    from .client import JenkinsClient

logger = logging.getLogger(__name__)

LABEL_SEPARATOR = " - "
SECTION_START_MARKER = "command execution"
SECTION_END_MARKER = "archive after execution"
UNNAMED_WARNING_AFTER = timedelta(minutes=60)
# Executor display name: "<repo> - #<issue> - <step> - #<build>". The separator
# is interpolated literally: it has no special meaning in a regex.
_SEP = LABEL_SEPARATOR
GROUP_NAME = re.compile(rf"^(?P<repo>.+?){_SEP}#(?P<issue>\d+){_SEP}.+{_SEP}#\d+$")
BUILD_NAME = re.compile(rf"{_SEP}#(?P<issue>\d+){_SEP}(?P<step>.+){_SEP}#\d+$")


def build_jenkins_label(repo_name: str, identifier: str, action: str) -> str:
    """Build the Jenkins job LABEL parameter.

    Returns:
        Formatted label string.
    """
    return LABEL_SEPARATOR.join((repo_name, identifier, action))


def is_unnamed(display_name: str, number: int) -> bool:
    """Tell whether a build still has no display name of its own.

    Args:
        display_name: Jenkins displayName of the build.
        number: Build number.

    Returns:
        True when the display name is "" or the Jenkins default "#<number>".
    """
    return display_name in ("", f"#{number}")


def issue_pattern(issue: int, repo: str | None) -> re.Pattern[str]:
    """Return the display-name regex for one issue (--issue).

    Executor builds are named ``<repo> - #<issue> - <step> - #<build>``.

    Args:
        issue: Issue number
        repo: Repository name as in the display name, or None for any repo

    Returns:
        The compiled pattern
    """
    prefix = f"^{re.escape(repo)}" if repo else ""
    # The separator is interpolated literally: the pattern is printed.
    return re.compile(f"{prefix}{LABEL_SEPARATOR}#{issue}{LABEL_SEPARATOR}")


class BuildName(NamedTuple):
    """Repo, issue and step of an Executor build."""

    repo: str
    issue: int
    step: str


# LABEL "<repo> - #<issue> - <step>"; display name adds " - #<build>".
BUILD_LABEL = re.compile(
    rf"^(?P<repo>.+?){_SEP}#(?P<issue>\d+){_SEP}(?P<step>.+?)(?:{_SEP}#\d+)?$"
)


def parse_build_name(text: str) -> BuildName | None:
    """Parse an Executor build's LABEL or display name.

    Args:
        text: ``<repo> - #<issue> - <step>``, optionally followed by
            `` - #<build>`` (the display name).

    Returns:
        The parsed name, or None for anything else (e.g. test builds named
        after a branch, or the Jenkins default ``#<build>``).
    """
    match = BUILD_LABEL.match(text)
    if match is None:
        return None
    return BuildName(match["repo"], int(match["issue"]), match["step"])


def parse_build(build: BuildInfo) -> BuildName | None:
    """Return repo, issue and step of an Executor build: its LABEL, else its display name.

    Args:
        build: A build; ``label`` is set only by the overview query.

    Returns:
        The parsed name, or None for test builds and unnamed builds without LABEL.
    """
    return parse_build_name(build.label or build.display_name)


def find_waiting_build(
    jenkins_client: JenkinsClient, job_path: str
) -> BuildInfo | None:
    """Return a running build of the executor job that is still waiting for an agent.

    The signal is the display name: the Executor pipeline sets currentBuild.displayName
    from LABEL right after it gets its agent executor (top-level ``agent`` in the
    Executor job's pipeline script), so a running build still named ``#<number>`` is
    waiting. If the pipeline ever renames before agent allocation, this check silently
    stops blocking. See docs/repository-setup/jenkins.md.

    Args:
        jenkins_client: Jenkins client used to list the job's running builds.
        job_path: Full path of the executor job, e.g. "Windows-Agents/Executor".

    Returns:
        The oldest waiting build, or None when the job has capacity.

    Raises:
        JenkinsError: If the build list cannot be read.
    """  # noqa: DOC502 - raised by get_recent_builds, part of this contract
    # Default limit (100) on purpose: the limit applies before the status
    # filter, so a small one could miss a long-running unnamed build.
    builds = jenkins_client.get_recent_builds(path=job_path, statuses=["running"])
    waiting = [b for b in builds if is_unnamed(b.display_name, b.number)]

    now = datetime.now(UTC)
    for build in waiting:
        age = now - build.timestamp
        if age > UNNAMED_WARNING_AFTER:
            logger.warning(
                "Executor job '%s': build #%d still unnamed after %d min: "
                "waiting for an agent, or a manual build without LABEL (%s)",
                job_path,
                build.number,
                int(age.total_seconds() // 60),
                build.url,
            )

    if not waiting:
        return None

    oldest = waiting[-1]  # builds are listed newest first
    logger.log(
        OUTPUT,
        "Executor job '%s' busy: build #%d is waiting for an agent (%s)",
        job_path,
        oldest.number,
        oldest.url,
    )
    return oldest
