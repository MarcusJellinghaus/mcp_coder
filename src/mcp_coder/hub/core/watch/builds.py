"""Build lines, finished builds, saved logs and stalled builds of the watch.

Build lines come from the ``BUILD_LIST`` fact, results of finished builds from
``FINISHED_BUILDS``, deduplicated by ``(job path, number)`` so a dropped
snapshot never loses a failure. A failed build's log is the ``LogCache`` file
the ``JenkinsSource`` already stored: read, saved byte for byte to
``--log-dir`` and scanned (``save_and_scan``); no new request. The logs of
``--since`` findings and start-check problems are downloaded through the
watch's ``fetch_log`` (``jenkins_console_output`` by default), then saved and
scanned the same way. A stalled build's saved file is the 20-line tail of
``LogGrowth``, scrubbed and not scanned.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path

from mcp_coder.jenkins_operations.builds import describe
from mcp_coder.jenkins_operations.client import JenkinsClient, create_jenkins_client
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.console_log import (
    LogBlock,
    log_block,
    watch_log_filename,
)
from mcp_coder.jenkins_operations.executor import is_unnamed
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_operations.log_files import save_log
from mcp_coder.jenkins_operations.models import BuildInfo

from ..model import Fact, HubSnapshot, IssueKey
from ..redaction import scrub_text
from ..sources.jenkins import FINISHED_BUILDS, FinishedBuild
from ..sources.log_growth import LogTail

BuildKey = tuple[str, int]
"""``(job path, number)``."""

LogFetch = Callable[[str, int], str]
"""``fetch(job_path, number)`` → console log text."""

NOT_IN_CACHE = "  log download failed: not in the log cache"


def _download_failed(exc: Exception) -> str:
    """Return ``  log download failed: <error>``, as the old watcher prints it."""
    return f"  log download failed: {exc}"


def jenkins_console_output() -> LogFetch:
    """Return a log fetch whose Jenkins client is created on its first call.

    A watch that never downloads a log never reads the Jenkins config. A
    failed creation (``ValueError``) is raised to the caller and not cached,
    so the next call tries again.
    """
    clients: list[JenkinsClient] = []

    def fetch(job_path: str, number: int) -> str:
        if not clients:
            clients.append(create_jenkins_client())
        return clients[0].get_console_output(job_path, number)

    return fetch


def save_and_scan(
    build: BuildInfo, text: str, log_dir: Path, saved_at: datetime
) -> LogBlock:
    """Save ``text`` to ``log_dir`` (created when missing); return its scrubbed block.

    The file holds the unscrubbed text byte for byte; only the block's lines
    are scrubbed. An ``OSError`` of the folder or the file reaches the caller.

    Args:
        build: The build the log belongs to, for the file name.
        text: The console log.
        log_dir: ``--log-dir``.
        saved_at: The save time, for the file name (local time).

    Returns:
        The block of the saved file.
    """
    target = log_dir / watch_log_filename(build.number, build.display_name, saved_at)
    log_dir.mkdir(parents=True, exist_ok=True)
    save_log(target, text)
    return log_block(text, target, clean=scrub_text)


def build_key(build: BuildInfo) -> BuildKey:
    """Return ``(job path, number)`` of a build."""
    return build.job_path, build.number


def build_ref(build: BuildInfo) -> str:
    """Return ``#<n> <display name>``: how mode ``all`` names a build in its lines."""
    return f"#{build.number} {build.display_name}"


def named(build: BuildInfo) -> bool:
    """Return whether the build has a display name of its own (not ``""`` or ``#<n>``).

    An executor build waiting for an agent keeps ``#<n>`` until the pipeline
    sets its name from ``LABEL``. Same test as ``since.py`` and the hub's
    waiting-build cells (``is_unnamed``).
    """
    return not is_unnamed(build.display_name, build.number)


def new_finished(
    snapshot: HubSnapshot,
    seen: set[BuildKey],
    keys: Callable[[IssueKey], bool],
) -> list[FinishedBuild]:
    """Return the ``FINISHED_BUILDS`` entries of watched keys not seen before.

    Args:
        snapshot: The hub snapshot.
        seen: ``(job path, number)`` of the builds already reported; the
            returned builds are added.
        keys: Whether an issue key is watched.

    Returns:
        The new entries in fact order; ``[]`` while the fact is missing or failed.
    """
    fact: Fact[tuple[FinishedBuild, ...]] | None = snapshot.global_facts.get(
        FINISHED_BUILDS
    )
    if fact is None or fact.error is not None or fact.value is None:
        return []
    new: list[FinishedBuild] = []
    for finished in fact.value:
        key = build_key(finished.build)
        if key in seen or not keys(finished.key):
            continue
        seen.add(key)
        new.append(finished)
    return new


def build_lines(
    previous: Mapping[BuildKey, str], builds: Sequence[BuildInfo]
) -> list[str]:
    """Return ``describe()`` of each build that is new or changed its status.

    Args:
        previous: The last printed status per ``(job path, number)``.
        builds: The watched builds of this snapshot.

    Returns:
        The build lines without time stamp, in start order.
    """
    ordered = sorted(builds, key=lambda b: (b.timestamp, b.number))
    return [describe(b) for b in ordered if previous.get(build_key(b)) != b.status]


def failed_log_lines(
    finished: FinishedBuild,
    cache: LogCache,
    log_dir: Path,
    label_line: str | None,
    saved_at: datetime,
) -> list[str]:
    """Save the cached log byte for byte to ``log_dir``; return its ``log:`` block.

    Args:
        finished: The failed build.
        cache: The log cache the ``JenkinsSource`` writes.
        log_dir: ``--log-dir``; created when missing.
        label_line: The watch's own ``  label: <from> → <to>`` line, printed
            after the block's header; ``None`` without one.
        saved_at: The save time, for the file name (local time).

    Returns:
        The header, the label line and the scrubbed match lines; without a
        cached log, or when saving or reading it fails, the ``log download
        failed`` line and the label line (the build's result still stands).
    """
    build = finished.build
    source = cache.path(build.job_path, build.number)
    label = [label_line] if label_line is not None else []
    if not source.is_file():
        return [NOT_IN_CACHE, *label]
    try:
        with source.open(encoding="utf-8", errors="replace", newline="") as file:
            text = file.read()
        block = save_and_scan(build, text, log_dir, saved_at)
    except OSError as exc:
        return [_download_failed(exc), *label]
    return [block.header, *label, *block.lines]


def fetched_log_lines(
    build: BuildInfo,
    cache: LogCache,
    fetch: LogFetch,
    log_dir: Path,
    saved_at: datetime,
) -> list[str]:
    """Save and scan a finished build's log; return its ``log:`` block.

    The log is read through the cache and downloaded on a miss.

    Args:
        build: The finished build.
        cache: The log cache; a downloaded log is stored there.
        fetch: Downloads the log on a cache miss.
        log_dir: ``--log-dir``; created when missing.
        saved_at: The save time, for the file name (local time).

    Returns:
        The header, ``  label: <change>`` when the log changes a label (the log's
        own record, scrubbed), and the match lines; on a failed download, save
        or missing Jenkins config the ``log download failed`` line alone.
    """
    try:
        text = cache.get(build.job_path, build.number, True, fetch)
        block = save_and_scan(build, text, log_dir, saved_at)
    except (JenkinsError, OSError, ValueError) as exc:
        return [_download_failed(exc)]
    label = [f"  label: {scrub_text(block.change)}"] if block.change else []
    return [block.header, *label, *block.lines]


def stalled_lines(
    build: BuildInfo, tail: LogTail, log_dir: Path, minutes: int, saved_at: datetime
) -> list[str]:
    """Save the scrubbed 20-line tail; return the stalled line and the tail line.

    Args:
        build: The running build whose log is quiet.
        tail: Its ``LogTail``.
        log_dir: ``--log-dir``; created when missing.
        minutes: ``--stall`` in minutes.
        saved_at: The save time, for the file name (local time).

    Returns:
        ``no new log output for <N> min: <build line>`` (without time stamp)
        and ``  log: <path> (last 20 lines, not scanned)``; when saving fails,
        the ``log download failed`` line instead of the tail line.
    """
    head = f"no new log output for {minutes} min: {describe(build)}"
    target = log_dir / watch_log_filename(build.number, build.display_name, saved_at)
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        save_log(target, "".join(f"{scrub_text(line)}\n" for line in tail.lines))
    except OSError as exc:
        return [head, _download_failed(exc)]
    return [head, f"  log: {target} (last 20 lines, not scanned)"]
