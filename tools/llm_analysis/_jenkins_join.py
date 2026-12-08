"""Join LLM timing turns to the Jenkins executor builds that ran them.

Executor builds are named ``<repo> - #<issue> - <workflow> - #<number>``
(see ``tools/jenkins_status_check.md``). A turn belongs to the build with the
same issue number whose run time contains the turn's start. Builds use
mcp-coder's own Jenkins configuration (``mcp-coder verify`` checks it).
"""

import re
from datetime import datetime
from typing import Any

from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_operations.client import create_jenkins_client
from mcp_coder.utils.repo_config import configured_executor_jobs

_NAME = re.compile(r"^(?P<repo>.+?) - #(?P<issue>\d+) - (?P<workflow>[\w-]+) - #\d+$")
_SLACK_S = 5.0  # clock skew between Jenkins and the transcript timestamps


def resolve_job(job: str | None) -> str:
    """Return ``job``, or the single executor job configured for mcp-coder.

    Raises:
        ValueError: When no job is given and the config names none or several.
    """
    if job is not None:
        return job
    jobs = configured_executor_jobs()
    if len(jobs) != 1:
        raise ValueError(f"pass --jenkins-job; configured executor jobs: {jobs}")
    return jobs[0]


def fetch_builds(job: str | None, cutoff: float, limit: int) -> list[BuildInfo]:
    """Fetch the executor builds started after ``cutoff`` (epoch seconds).

    Args:
        job: Jenkins job path; None uses the single configured executor job.
        cutoff: Oldest turn start of interest (epoch seconds).
        limit: Newest builds to request. Above 100 Jenkins answers from
            ``allBuilds``, which times out somewhere above ~1500 builds.

    Returns:
        Builds newest first.
    """
    client = create_jenkins_client()
    builds = client.get_recent_builds(limit=limit, path=resolve_job(job))
    kept = [b for b in builds if b.timestamp.timestamp() >= cutoff - 86400]
    if len(kept) == len(builds) == limit:
        print(f"Jenkins: all {limit} builds are in range; raise --jenkins-limit")
    return kept


def join_builds(
    builds: list[BuildInfo], turns: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Set ``repo``, ``build`` and ``jenkins_workflow`` on the matching turns.

    Args:
        builds: Executor builds.
        turns: Turn rows from ``extract_llm_timing`` (updated in place).

    Returns:
        One row per build with its duration and the LLM wall time inside it.
    """
    spans: dict[str, list[tuple[float, float, BuildInfo, dict[str, str]]]] = {}
    for build in builds:
        match = _NAME.match(build.display_name)
        if not match:
            continue
        start = build.timestamp.timestamp()
        end = start + build.duration_ms / 1000 if build.duration_ms else float("inf")
        spans.setdefault(match["issue"], []).append(
            (start, end, build, match.groupdict())
        )

    llm_s: dict[int, float] = {}
    llm_turns: dict[int, int] = {}
    for turn in turns:
        turn_start = datetime.fromisoformat(turn["start"]).timestamp()
        candidates = [
            s
            for s in spans.get(str(turn.get("issue") or ""), [])
            if s[0] - _SLACK_S <= turn_start <= s[1] + _SLACK_S
        ]
        if not candidates:
            continue
        _start, _end, build, parts = max(candidates, key=lambda s: s[0])
        turn["repo"] = parts["repo"]
        turn["jenkins_workflow"] = parts["workflow"]
        turn["build"] = build.number
        llm_s[build.number] = llm_s.get(build.number, 0.0) + float(turn["wall_s"])
        llm_turns[build.number] = llm_turns.get(build.number, 0) + 1

    rows: list[dict[str, Any]] = []
    for issue_spans in spans.values():
        for _start, _end, build, parts in issue_spans:
            duration = (build.duration_ms or 0) / 1000
            in_llm = llm_s.get(build.number, 0.0)
            rows.append(
                {
                    "build": build.number,
                    "repo": parts["repo"],
                    "issue": parts["issue"],
                    "jenkins_workflow": parts["workflow"],
                    "status": build.status,
                    "start": build.timestamp.astimezone().isoformat(timespec="seconds"),
                    "duration_s": round(duration, 1),
                    "llm_turns": llm_turns.get(build.number, 0),
                    "llm_wall_s": round(in_llm, 1),
                    "outside_llm_s": round(max(duration - in_llm, 0.0), 1),
                }
            )
    return sorted(rows, key=lambda r: r["build"])
