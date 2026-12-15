"""``jenkins_cell`` contributor: the row's newest Jenkins build as a view value.

The newest build of the ``JENKINS`` part wins; without one the row falls back
to ``RowMemory.last_build``, so a finished build stays visible after it left
the poll. A running build from memory is not shown. The cell carries the
log excerpt of ``RowMemory.build_excerpt`` only when it belongs to the shown
build.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mcp_coder.jenkins_operations.console_log import LogExcerpt
from mcp_coder.jenkins_operations.executor import is_unnamed, parse_build

from ..model import AssessContext, CellKey, RowFacts
from ..sources.jenkins import JENKINS
from .base import RowDraft


@dataclass(frozen=True)
class JenkinsCell:  # pylint: disable=too-many-instance-attributes
    """What the Jenkins column shows of one build."""

    number: int
    status: str
    """``BuildInfo.status``."""
    url: str
    waiting: bool
    """Running without an agent yet (no display name of its own)."""
    running_minutes: int | None
    """Minutes since the start; only while running."""
    step: str | None
    start: datetime
    duration_ms: int | None
    label: str
    """The ``LABEL`` parameter, else the display name."""
    excerpt: LogExcerpt | None = None
    """Matched log lines of this build; only a build that ended failure,
    unstable or aborted while the hub ran."""


JENKINS_CELL: CellKey[JenkinsCell] = CellKey("jenkins")


class JenkinsCellContributor:
    """Sets ``JENKINS_CELL`` from the row's newest build."""

    name = "jenkins_cell"
    order = 150

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the cell; no build in the part nor in memory leaves it unset."""
        fact = facts.get(JENKINS)
        memory = ctx.memory.get(facts.key)
        build = fact.value.newest if fact is not None and fact.value else None
        if build is None:
            build = memory.last_build if memory is not None else None
            # Each poll lists every running build, so a running build held only
            # in memory is one Jenkins no longer reports (e.g. not configured);
            # showing it would count its minutes up for ever.
            if build is not None and build.status == "running":
                build = None
        if build is None:
            return
        running = build.status == "running"
        minutes = (
            int((ctx.now - build.timestamp).total_seconds() // 60) if running else None
        )
        label = build.label or build.display_name
        parsed = parse_build(build)
        # The source stores only problem builds and a finished build's result
        # never changes, so a matching key is enough; ``JenkinsCell`` has no
        # job path, hence the comparison against the chosen build.
        stored = memory.build_excerpt if memory is not None else None
        excerpt = (
            stored.excerpt
            if stored is not None and stored.build == (build.job_path, build.number)
            else None
        )
        draft.set_cell(
            JENKINS_CELL,
            JenkinsCell(
                number=build.number,
                status=build.status,
                url=build.url,
                waiting=running and is_unnamed(build.display_name, build.number),
                running_minutes=minutes,
                step=parsed.step if parsed is not None else None,
                start=build.timestamp,
                duration_ms=build.duration_ms,
                label=label,
                excerpt=excerpt,
            ),
        )
