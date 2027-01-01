"""The agent nodes each executor job last ran on, read from console logs.

A Pipeline build logs ``Running on <node> in <path>`` for every node it uses.
All of them count: reading only the first would miss a node a later stage needs.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable, Sequence

from mcp_coder.jenkins_operations.builds import build_end
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.executor import is_unnamed
from mcp_coder.jenkins_operations.models import BuildInfo

logger = logging.getLogger(__name__)

_NODE_LINE = re.compile(
    # Optional timestamp prefix: "[2026-01-01T10:00:00.000Z] " or "10:00:00  ".
    r"^(?:\[\d{4}-\d\d-\d\dT[^\]\n]*\] |\d\d:\d\d:\d\d +)?"
    # The path start (Unix, drive letter, UNC) rejects other "Running on" lines.
    r"Running on (.+?) in (?:/|[A-Za-z]:\\|\\\\)",
    re.MULTILINE,
)
_BUILT_IN = frozenset({"Jenkins", "the built-in node"})


def parse_nodes(log: str) -> frozenset[str] | None:
    """Return the agent nodes a console log ran on.

    Args:
        log: Full console log of a build.

    Returns:
        The node names without the built-in node, so empty when the build ran
        on that only; ``None`` when the log has no node line.
    """
    names = _NODE_LINE.findall(log)
    if not names:
        return None
    return frozenset(names) - _BUILT_IN


class JobNodes:
    """Per job path, the newest read build and the nodes known from it."""

    def __init__(self) -> None:
        self._known: dict[str, tuple[int, frozenset[str] | None]] = {}

    def update(
        self,
        builds: Sequence[BuildInfo],
        paths: Iterable[str],
        fetch: Callable[[str, int], str],
    ) -> dict[str, frozenset[str]]:
        """Read the log of each path's newest finished build, once per build.

        A failed download or a log without a node line keeps the previous nodes
        and is not retried.

        Args:
            builds: Builds of the poll.
            paths: Job paths to look up.
            fetch: Returns a finished build's console log, called as
                ``fetch(job_path, number)``; may raise ``JenkinsError``.

        Returns:
            The nodes of each of ``paths`` for which they are known.
        """
        known: dict[str, frozenset[str]] = {}
        for path in paths:
            # Unnamed builds never got an agent.
            newest = max(
                (
                    build
                    for build in builds
                    if build.job_path == path
                    and build_end(build) is not None
                    and not is_unnamed(build.display_name, build.number)
                ),
                key=lambda b: (b.timestamp, b.number),
                default=None,
            )
            number, nodes = self._known.get(path, (None, None))
            if newest is not None and newest.number != number:
                parsed = self._read(path, newest.number, fetch)
                if parsed is not None:
                    nodes = parsed
                self._known[path] = (newest.number, nodes)
            # An empty set is a known answer, so no truthiness test.
            if nodes is not None:
                known[path] = nodes
        return known

    def _read(
        self, path: str, number: int, fetch: Callable[[str, int], str]
    ) -> frozenset[str] | None:
        """Return the nodes of one build; ``None`` when they cannot be read."""
        try:
            log = fetch(path, number)
        except JenkinsError as exc:
            logger.warning("Console log of %s #%d unavailable: %s", path, number, exc)
            return None
        return parse_nodes(log)
