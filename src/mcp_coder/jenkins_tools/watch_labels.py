"""Helpers for the watcher, in three parts.

Log scan: save a build's console log and scan its command section (between the
Executor's "command execution ===" and "archive after execution ===" lines)
for errors, warnings and deciding lines; print that line range and the last
label change, and return the status label the log ended on.

Label rule: read labels.json at runtime (no label names hard-coded) and decide
whether a status label ends the watch: your-turn, done, keep watching, or,
for an entry without a Jenkins listing, stuck after the idle timeout (entries
with a listing: watch_stuck).

GitHub read: read issues' labels, state and update time through the shared
issue cache (the repo from [coordinator.repos.<repo>]); one read covers
several issues of a repo. Check whether an executor build waits for an agent.
The merge of the read with the log label is
mcp_coder.jenkins_operations.console_log.current_status.
"""

import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from mcp_coder.config.label_config import (
    get_ignore_label_names,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.jenkins_operations import JenkinsClient, JenkinsError
from mcp_coder.jenkins_operations.console_log import (
    LOG_PATTERNS,
    IssueRead,
    command_section,
    label_change,
    new_label,
    scan_log,
    watch_log_filename,
)
from mcp_coder.jenkins_operations.executor import find_waiting_build
from mcp_coder.jenkins_operations.log_files import save_log
from mcp_coder.mcp_workspace_github import (
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
    get_github_token,
    get_issue_cache_last_checked,
    set_traffic_log_context,
)
from mcp_coder.utils.repo_config import load_repo_config
from mcp_coder.utils.user_config import get_cache_refresh_minutes
from mcp_coder.workflow_utils.issue_helpers import ignore_reasons

MAX_PRINTED_MATCHES = 25
# Warnings can be long and are rarely the cause; errors and decisions print in full.
MAX_WARNING_WIDTH = 200


def inspect_log(
    client: JenkinsClient,
    job_path: str,
    number: int,
    log_dir: Path,
    display_name: str = "",
    saved_at: datetime | None = None,
    fetch: Callable[[str, int], str] | None = None,
) -> tuple[bool, str | None]:
    """Save a build's console log (so far, if it still runs) and print what the scan found.

    Args:
        client: Jenkins client
        job_path: Full job path, e.g. "Windows-Agents/Executor"
        number: Build number
        log_dir: Directory for the log file
        display_name: Jenkins displayName, for the file name
        saved_at: Save time for the file name; None for now
        fetch: (job_path, number) -> console log, e.g. through a cache;
            None for client.get_console_output

    Returns:
        (saved, label): saved is False if the log could not be downloaded or
        saved; label is the label the last label change ends on, None without one
    """
    target = log_dir / watch_log_filename(
        number, display_name, saved_at or datetime.now()
    )
    try:
        text = (fetch or client.get_console_output)(job_path, number)
        log_dir.mkdir(parents=True, exist_ok=True)
        save_log(target, text)
    except (JenkinsError, OSError) as e:
        print(f"  log download failed: {e}", flush=True)
        return False, None
    section = command_section(text)
    if section is None:
        where = "no command section, whole log scanned"
        matches = scan_log(text)
    else:
        where = f"command section: lines {section[0]}-{section[1]}"
        matches = scan_log(text, *section)
    counts = ", ".join(
        f"{kind} {sum(m.kind == kind for m in matches)}" for kind, _ in LOG_PATTERNS
    )
    print(f"  log: {target} ({len(text.splitlines())} lines; {where}; {counts})")
    change = label_change(matches)
    if change:
        print(f"  label: {change}")
    for match in matches[:MAX_PRINTED_MATCHES]:
        shown = (
            match.text[:MAX_WARNING_WIDTH] if match.kind == "warning" else match.text
        )
        print(f"  {match.line_number:>6}: {shown}")
    if len(matches) > MAX_PRINTED_MATCHES:
        print(f"  ... {len(matches) - MAX_PRINTED_MATCHES} more, see the log file")
    sys.stdout.flush()
    return True, new_label(change) if change else None


# Label categories whose next step is a bot's: the watch keeps going.
KEEP_WATCHING = frozenset({"bot_pickup", "bot_busy"})


class Labels(NamedTuple):
    """labels.json, as the watcher needs it."""

    workflow: dict[str, dict[str, Any]]  # label name -> raw workflow_labels entry
    ignore: dict[str, str]  # lower-cased ignore-label name -> configured name


def load_labels() -> Labels:
    """Read the bundled labels.json.

    Returns:
        The workflow labels by name and the ignore labels by lower-cased name
    """
    config = load_labels_config(get_labels_config_path())
    workflow = {label["name"]: label for label in config["workflow_labels"]}
    ignore = {name.lower(): name for name in get_ignore_label_names(config)}
    return Labels(workflow, ignore)


def decide(
    labels: Labels,
    status: list[str],
    closed: bool = False,
    ignored: list[str] | None = None,
) -> tuple[str | None, str]:
    """Apply the label rule: does the watch end, and with which result?

    Order: closed, ignore label, merged, several labels, bot labels keep
    watching, everything else is a human's step. An empty status counts as
    "none"; the caller decides when an empty read is trusted.

    Args:
        labels: Result of load_labels
        status: The issue's status labels
        closed: Whether the issue is closed
        ignored: The issue's ignore labels

    Returns:
        (result, detail): result is "done", "your-turn", or None to keep
        watching; detail goes after the result on the RESULT: line
    """
    if closed:
        return "done", "closed"
    if ignored:
        return "your-turn", f"{','.join(status) or 'none'} ({','.join(ignored)})"
    merged = [
        s for s in status if labels.workflow.get(s, {}).get("internal_id") == "merged"
    ]
    if merged:
        return "done", merged[0]
    if len(status) != 1:
        return "your-turn", ",".join(status) or "none"
    # An unknown status-* label has no entry: a human has to look.
    entry = labels.workflow.get(status[0], {})
    if entry.get("category") in KEEP_WATCHING or entry.get("bots_follow_up"):
        return None, status[0]
    return "your-turn", status[0]


def next_commands(
    labels: Labels, status: list[str], ignored: list[str] | None = None
) -> str | None:
    """Return the commands labels.json suggests for the issue's status label.

    Args:
        labels: Result of load_labels
        status: The issue's status labels
        ignored: The issue's ignore labels

    Returns:
        E.g. "/issue_analyse, /discuss"; None unless there is exactly one
        status label and no ignore label, or when the label has no commands
    """
    if len(status) != 1 or ignored:
        return None
    entry = labels.workflow.get(status[0], {})
    commands = entry.get("vscodeclaude", {}).get("commands", [])
    return ", ".join(commands) or None


def timeout_result(labels: Labels, label: str) -> str:
    """Return the result when a label sat unchanged for the idle timeout.

    Applies to follow-up labels, and to bot labels of entries without a Jenkins
    listing; a listed entry's bot label is decided by watch_stuck instead.

    Args:
        labels: Result of load_labels
        label: The unchanged status label

    Returns:
        "stuck" for a bot pickup/busy label, else "your-turn" (a label the
        bots only follow up on, e.g. status-10)
    """
    category = labels.workflow.get(label, {}).get("category")
    return "stuck" if category in KEEP_WATCHING else "your-turn"


# A cache older than this was not refreshed by the read: its labels may be stale.
CACHE_FRESH_MINUTES = 2


class GitHubReadError(Exception):
    """A GitHub read failed: exception, rate limit, stale cache or issue missing."""


def ignored_names(labels: Labels, read: IssueRead | None) -> list[str]:
    """Return the issue's ignore labels, plus BLOCKED_BY_DEPENDENCY for an open native blocker.

    The rule is workflow_utils.issue_helpers.ignore_reasons, shared with the
    coordinator.

    Args:
        labels: Result of load_labels
        read: Result of GitHubCheck.read, None without one

    Returns:
        The matching label names as written on the issue, then the pseudo-name
    """
    if read is None:
        return []
    return ignore_reasons(read.names, read.dependency_blocked, labels.ignore)


def _parse_time(value: str | None) -> datetime | None:
    """Parse an ISO timestamp; a naive one counts as UTC.

    A malformed value propagates ``ValueError`` from ``datetime.fromisoformat``.

    Args:
        value: ISO 8601 timestamp, or None

    Returns:
        Timezone-aware datetime, or None for None
    """
    if value is None:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class IssueReads(NamedTuple):
    """One issue-cache read of a repo."""

    reads: dict[int, IssueRead | None]  # requested number -> read; None: not cached
    cached: list[Mapping[str, Any]]  # the raw cached issues (all of the repo)
    read_at: datetime | None  # the cache's last check


def issue_read(raw: Mapping[str, Any], read_at: datetime | None) -> IssueRead:
    """Convert one raw cached issue.

    Bad data propagates ``KeyError`` (a missing field), ``ValueError`` (a
    malformed update time) or ``TypeError`` (a field of the wrong type).

    Args:
        raw: The issue as the issue cache holds it
        read_at: The cache's last check

    Returns:
        The issue's labels, state, update time and dependency block
    """
    return IssueRead(
        list(raw["labels"]),
        raw["state"] == "closed",
        _parse_time(raw["updated_at"]),
        # .get(): cache entries from older tool envs lack the key.
        (raw.get("blocked_by_open") or 0) > 0,
        read_at=read_at,
    )


def read_issues(
    repo_id: RepoIdentifier,
    repo_url: str,
    issues: list[int],
    utcnow: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> IssueReads:
    """Refresh the issue cache once and return each listed issue's read.

    The cache counts as fresh when any session refreshed it within
    CACHE_FRESH_MINUTES.

    Args:
        repo_id: The repo's identifier
        repo_url: The repo's GitHub URL
        issues: Issue numbers to read
        utcnow: Current time, timezone-aware UTC

    Returns:
        The reads: issue number -> IssueRead, or None when the issue is not
        in the cache, one key per requested issue in request order; the raw
        cached issues of the repo; the cache's last check

    Raises:
        GitHubReadError: On an exception (rate limits included), a stale
            cache, or malformed issue data
    """
    try:
        cached = get_all_cached_issues(
            repo_id,
            IssueManager(repo_url=repo_url),
            additional_issues=issues,
            cache_refresh_minutes=get_cache_refresh_minutes(),
        )
        checked = get_issue_cache_last_checked(repo_id)
    except Exception as e:  # pylint: disable=broad-exception-caught
        raise GitHubReadError(str(e) or type(e).__name__) from e
    if checked is None or utcnow() - checked > timedelta(minutes=CACHE_FRESH_MINUTES):
        raise GitHubReadError("issue cache not refreshed")
    by_number = {i.get("number"): i for i in cached}
    result: dict[int, IssueRead | None] = {}
    try:
        for number in issues:
            raw = by_number.get(number)
            result[number] = None if raw is None else issue_read(raw, checked)
    except (KeyError, ValueError, TypeError) as e:
        raise GitHubReadError(f"unexpected issue data: {e}") from e
    return IssueReads(result, list(cached), checked)


@dataclass(frozen=True)
class GitHubCheck:
    """Reads one issue through the shared issue cache, and the executor's queue."""

    issue: int
    repo_url: str
    repo_id: RepoIdentifier
    executor_job: str
    utcnow: Callable[[], datetime] = lambda: datetime.now(UTC)

    def read(self) -> IssueRead:
        """Refresh the issue cache and return the issue's labels and state.

        Returns:
            The issue as read

        Raises:
            GitHubReadError: On any failure: an exception (rate limits
                included), a stale cache, a missing issue or malformed data
        """
        found = read_issues(self.repo_id, self.repo_url, [self.issue], self.utcnow)
        read = found.reads[self.issue]
        if read is None:
            raise GitHubReadError(f"issue #{self.issue} not in the issue cache")
        return read

    def waiting_build(self, client: JenkinsClient) -> bool:
        """Return whether a build of the executor job waits for an agent.

        Args:
            client: Jenkins client

        Returns:
            True while an executor build waits for an agent
        """
        return find_waiting_build(client, self.executor_job) is not None


def github_setup(
    issue: int | None, repo: str | None
) -> tuple[GitHubCheck | None, str | None]:
    """Prepare the GitHub check for --issue / --repo.

    Args:
        issue: --issue, None when watching all builds
        repo: --repo, the [coordinator.repos.<repo>] section name

    Returns:
        (check, None) when the check works; (None, note) with the reason the
        watch runs on the logs only; (None, None) without an issue
    """
    if issue is None:
        return None, None
    if not repo:
        return (
            None,
            "note: --issue without --repo: no GitHub check, watching the logs only",
        )
    config = load_repo_config(repo)
    url, job = config["repo_url"], config["executor_job_path"]
    if not isinstance(url, str) or not url or not isinstance(job, str) or not job:
        return None, (
            f"note: [coordinator.repos.{repo}] has no repo_url / executor_job_path: "
            "no GitHub check, watching the logs only"
        )
    try:
        repo_id = RepoIdentifier.from_repo_url(url)
    except ValueError as e:
        return (
            None,
            f"note: invalid repo_url ({e}): no GitHub check, watching the logs only",
        )
    if not get_github_token():
        return None, "note: no GitHub token: no GitHub check, watching the logs only"
    set_traffic_log_context("jenkins_watch")
    return GitHubCheck(issue, url, repo_id, job), None
