"""Pure functions for listing recent Jenkins builds.

All functions here are I/O-free: they build the ``tree=`` query, flatten the
JSON response into BuildInfo objects, and select, validate and name builds.

Jenkins has no recursive ``tree`` syntax, so build_tree_query spells out the
nested ``jobs[...]`` levels down to MAX_DEPTH. Jobs nested deeper than
MAX_DEPTH (counting folders and multibranch projects) are not reported.
"""

import re
from collections.abc import Collection, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from .diagnostics import job_url_path
from .executor import is_unnamed
from .models import BuildInfo, OfflineNode

VALID_STATUSES: tuple[str, ...] = (
    "running",
    "success",
    "unstable",
    "failure",
    "aborted",
    "not_built",
    "unknown",
)
PROBLEM_STATUSES = frozenset({"failure", "unstable", "aborted"})
"""Build results that mean something went wrong (watch, hub)."""
MAX_DEPTH = 4
BUILDS_CAP = 100  # Jenkins returns at most the newest 100 builds per job via `builds`

EXECUTORS_QUERY = (
    "?tree=busyExecutors,totalExecutors,"
    "computer[displayName,offline,temporarilyOffline,offlineCauseReason,"
    "offlineCause[description]]"
)
# Jenkins adds ``_class`` to every object; the built-in node's ends with this.
_BUILT_IN_NODE_CLASS_SUFFIX = "$MasterComputer"
QUEUE_QUERY = "?tree=items[id,inQueueSince,actions[parameters[name,value]]]"

_BUILD_FIELDS = "number,building,result,timestamp,duration,url,displayName"
BUILD_QUERY = "?tree=" + _BUILD_FIELDS
_PARAMETERS = ",actions[parameters[name,value]]"
PARAMETER_BUILD_FIELDS = _BUILD_FIELDS + _PARAMETERS
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def map_status(build: dict[str, Any]) -> str:
    """Map a raw Jenkins build dict to one of VALID_STATUSES.

    Args:
        build: Build dict with ``building`` and ``result`` keys

    Returns:
        "running" while building, else the lowercased result or "unknown"
    """
    if build.get("building"):
        return "running"
    result = build.get("result")
    return str(result).lower() if result else "unknown"


def split_job_path(job_path: str) -> tuple[str, str]:
    """Split a Jenkins fullName into folder and job name.

    Args:
        job_path: Jenkins fullName, e.g. "A/B/job"

    Returns:
        Tuple of (folder, job_name); folder is "" at top level
    """
    folder, _, name = job_path.rpartition("/")
    return folder, name


def build_tree_query(limit: int, parameters: bool = False) -> str:
    """Build the ``?tree=`` query for recent builds of all jobs.

    Args:
        limit: Maximum number of builds requested per job
        parameters: Also request each build's parameters (``actions``)

    Returns:
        Query string starting with "?tree=", asking for the item's own builds
        (Jenkins ignores them on the root and on folders) and its jobs,
        nested MAX_DEPTH levels deep
    """
    field = "builds" if limit <= BUILDS_CAP else "allBuilds"
    fields = _BUILD_FIELDS + (_PARAMETERS if parameters else "")
    level = f"fullName,url,{field}[{fields}]{{0,{limit}}}"
    inner = level
    for _ in range(MAX_DEPTH - 1):
        inner = f"{level},jobs[{inner}]"
    return f"?tree={level},jobs[{inner}]"


def parameter_value(actions: Any, name: str) -> str | None:
    """Return the value of a build or queue parameter.

    Args:
        actions: Jenkins ``actions`` list (any action shape; None allowed)
        name: Parameter name, e.g. "LABEL"

    Returns:
        The value when it is a string; None when absent or not a string
    """
    for action in actions or []:
        if not isinstance(action, dict):
            continue
        for param in action.get("parameters") or []:
            if isinstance(param, dict) and param.get("name") == name:
                value = param.get("value")
                return value if isinstance(value, str) else None
    return None


def parse_executors(computer: dict[str, Any]) -> tuple[int, int]:
    """Read the executor counts from a ``computer`` response.

    Args:
        computer: JSON response of ``computer/api/json`` with EXECUTORS_QUERY

    Returns:
        Tuple of (busy, total) executors; a missing count is 0
    """
    busy = int(computer.get("busyExecutors") or 0)
    total = int(computer.get("totalExecutors") or 0)
    return busy, total


def parse_offline_nodes(computer: dict[str, Any]) -> tuple[OfflineNode, ...]:
    """Read the offline agents from a ``computer`` response.

    Args:
        computer: JSON response of ``computer/api/json`` with EXECUTORS_QUERY

    Returns:
        Offline nodes in Jenkins order; the built-in node is skipped even
        when offline, missing fields default to "" / False. The reason is
        ``offlineCauseReason``, else ``offlineCause.description``: Jenkins
        can leave the first empty while the second says why
    """
    nodes: list[OfflineNode] = []
    for node in computer.get("computer") or []:
        if not node.get("offline"):
            continue
        if str(node.get("_class", "")).endswith(_BUILT_IN_NODE_CLASS_SUFFIX):
            continue
        cause = node.get("offlineCause") or {}
        reason = node.get("offlineCauseReason") or cause.get("description")
        nodes.append(
            OfflineNode(
                name=str(node.get("displayName") or ""),
                temporarily=bool(node.get("temporarilyOffline")),
                reason=str(reason or ""),
            )
        )
    return tuple(nodes)


def parse_queue(queue: dict[str, Any]) -> tuple[int, tuple[str, ...]]:
    """Count the queue items that carry build parameters.

    A parameterless item (the PlaceholderTask of a build waiting for an agent)
    is not counted.

    Args:
        queue: JSON response of ``queue/api/json`` with QUEUE_QUERY

    Returns:
        Tuple of (counted items, LABEL values of those that have one)
    """
    queued = 0
    labels: list[str] = []
    for item in queue.get("items") or []:
        actions = item.get("actions") or []
        if not any(isinstance(a, dict) and a.get("parameters") for a in actions):
            continue
        queued += 1
        label = parameter_value(actions, "LABEL")
        if label:
            labels.append(label)
    return queued, tuple(labels)


def parse_build(build: dict[str, Any], job_path: str, base_url: str) -> BuildInfo:
    """Turn one raw Jenkins build dict into a BuildInfo.

    The url is built from ``base_url``, not read from the dict: Jenkins builds
    its own ``url`` from its "Jenkins URL" setting, which can be ``localhost``.

    Args:
        build: Build dict with the _BUILD_FIELDS keys, optionally ``actions``
        job_path: Jenkins fullName of the build's job
        base_url: Configured server URL without a trailing slash

    Returns:
        BuildInfo; ``duration_ms`` is None while running or without a result,
        ``label`` is None when the dict has no ``actions`` (as with BUILD_QUERY),
        ``url`` is ``<base_url>/job/.../<number>/``
    """
    folder, job_name = split_job_path(job_path)
    status = map_status(build)
    return BuildInfo(
        job_path=job_path,
        folder=folder,
        job_name=job_name,
        number=build["number"],
        status=status,
        timestamp=datetime.fromtimestamp(build["timestamp"] / 1000, tz=UTC),
        duration_ms=(
            None if status in ("running", "unknown") else build.get("duration")
        ),
        url=f"{base_url}{job_url_path(job_path)}/{build['number']}/",
        display_name=build.get("displayName") or "",
        label=parameter_value(build.get("actions"), "LABEL"),
    )


def flatten_builds(tree: dict[str, Any], base_url: str) -> list[BuildInfo]:
    """Flatten a ``tree=`` response into BuildInfo objects.

    Args:
        tree: JSON response: a job (own ``builds``) or a root/folder (nested
            ``jobs`` lists)
        base_url: Configured server URL without a trailing slash; the build
            urls are built from it (see parse_build)

    Returns:
        Builds in tree order (unsorted); [] when the tree has no builds
    """
    result: list[BuildInfo] = []
    builds = tree.get("builds") or tree.get("allBuilds") or []
    if builds:
        job_path = tree["fullName"]
        result.extend(parse_build(b, job_path, base_url) for b in builds)
    for job in tree.get("jobs") or []:
        result.extend(flatten_builds(job, base_url))
    return result


def validate_statuses(statuses: Iterable[str] | None) -> None:
    """Check that every status is one of VALID_STATUSES.

    Args:
        statuses: Statuses to check, or None

    Raises:
        ValueError: If a status is not in VALID_STATUSES
    """
    for status in statuses or ():
        if status not in VALID_STATUSES:
            raise ValueError(
                f"Unknown status '{status}'. Valid values: {', '.join(VALID_STATUSES)}"
            )


def select_builds(
    builds: list[BuildInfo],
    limit: int,
    statuses: Collection[str] | None,
    name_pattern: re.Pattern[str] | None = None,
) -> list[BuildInfo]:
    """Filter by display name, keep the newest ``limit``, then filter by status.

    Args:
        builds: Builds from all jobs, in any order
        limit: Number of newest builds to keep before filtering by status
        statuses: Statuses to keep, or None/empty for all
        name_pattern: Regex searched in the display name, applied before
            ``limit``; None keeps all

    Returns:
        New list, newest first
    """
    if name_pattern is not None:
        builds = [b for b in builds if name_pattern.search(b.display_name)]
    newest = sorted(builds, key=lambda b: b.timestamp, reverse=True)[:limit]
    if not statuses:
        return newest
    return [b for b in newest if b.status in statuses]


def select_overview(builds: list[BuildInfo], recent_limit: int) -> list[BuildInfo]:
    """Keep every running build plus the newest ``recent_limit`` finished ones.

    Args:
        builds: Builds in any order
        recent_limit: Number of newest finished builds to keep

    Returns:
        New list, newest first
    """
    running = [b for b in builds if b.status == "running"]
    finished = sorted(
        (b for b in builds if b.status != "running"),
        key=lambda b: b.timestamp,
        reverse=True,
    )[:recent_limit]
    return sorted(running + finished, key=lambda b: b.timestamp, reverse=True)


def log_filename(job_path: str, number: int, display_name: str = "") -> str:
    """Return a filesystem-safe filename for a build's console log.

    Args:
        job_path: Jenkins fullName (URL-encoded segments are kept as-is)
        number: Build number
        display_name: Jenkins displayName; used instead of job path and number
            when the build set its own (anything but "" or "#<number>")

    Returns:
        Filename like "A_B_job_5.txt" or "proj - #12 - implement - #5.txt"
    """
    if not is_unnamed(display_name, number):
        return _INVALID_FILENAME_CHARS.sub("_", display_name) + ".txt"
    return _INVALID_FILENAME_CHARS.sub("_", job_path) + f"_{number}.txt"


def changed_builds(
    previous: list[BuildInfo], current: list[BuildInfo]
) -> list[BuildInfo]:
    """Return the builds that are new or changed status.

    Keyed on job and number: the display name changes once a build gets an agent.

    Args:
        previous: Builds of the last poll
        current: Builds of this poll

    Returns:
        Changed builds, in the order of ``current``
    """
    status_before = {(b.job_path, b.number): b.status for b in previous}
    return [b for b in current if status_before.get((b.job_path, b.number)) != b.status]


def describe(build: BuildInfo) -> str:
    """Return a one-line summary of a build, as the watchers print it.

    Args:
        build: The build

    Returns:
        ``<status padded to 8> #<n>  <display name>``
    """
    return f"{build.status:<8} #{build.number}  {build.display_name}"


def build_end(build: BuildInfo) -> datetime | None:
    """Return when a build finished.

    Args:
        build: A finished build

    Returns:
        Start plus duration; None without a duration
    """
    if build.duration_ms is None:
        return None
    return build.timestamp + timedelta(milliseconds=build.duration_ms)
