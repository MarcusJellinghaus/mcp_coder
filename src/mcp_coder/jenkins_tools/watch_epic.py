"""Epic mode of the watcher's --epic: the watch list derived from an epic.

The candidates of epic N are its sub-issues in the epic's repo: the refs in the
epic's cached ``sub_issues``, then the cached issues whose ``parent`` is the
epic (a fallback for a cache without ``sub_issues``), then the --issues
entries. Sub-issues of other repos are ignored: those come via --issues. The
epic itself is never a candidate. Each candidate is an ``Entry`` for the whole
run; the watched entries are the candidates that currently need watching.

rebuild runs on the repos' last reads: entries leave after a your-turn / done
event or when no longer a candidate, and open candidates join at a bot or
follow-up label. Also holds watch()'s event-mode decisions: the repeat check
(fresh, report: an event prints once per entry state) and the per-issue
waiting / heartbeat keys.

Epic mode (--epic N): watch() reads every repo at start (also with
--watch-only, also with no entry yet), then whenever a read is due, running
builds or not. After the start read and at the end of every poll, rebuild
updates the watched set: an entry leaves after its your-turn / done event, or
silently when no longer a candidate; an open candidate joins when a read shows
it at one bot or follow-up label other than the one it left at, or when a new
build of it shows in the Jenkins listing. The listing's name pattern covers
the open candidates (a pattern matching nothing when there are none); builds
first seen after a pattern change are no news. Under --watch-only the entries
joined at start get their label only; the first due read decides.

A result about entries prints "EVENT: <name> <entry>[ <detail>]; listed
HH:MM:SS" once per entry state (fresh, report) and the watch goes on; --since
findings are unresolved events. Instead of idle and heartbeat results: per
issue "EVENT: waiting <entry> <label> (<reason>; running builds: ...)" once
per wait at a pickup label, and "EVENT: heartbeat <entry>" once per --report
interval of a running build. Only "RESULT: done <epic>" (the epic closed, or
every candidate closed or merged) and "RESULT: jenkins-error" end the watch.

Pure: no printing, no clock. Never import watch here: that import would be
circular.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_operations.console_log import current_status
from mcp_coder.mcp_workspace_github import get_github_token

from .watch_issues import (
    Entry,
    Repo,
    WatchList,
    combined_pattern,
    entry_of,
    setup_issues,
)
from .watch_labels import KEEP_WATCHING, Labels, issue_read

Key = tuple[str, int]  # (lower-cased "owner/repo", issue number)
NEVER = re.compile(r"(?!)")  # a Jenkins name pattern that matches no build
LEAVING = frozenset({"your-turn", "done"})  # events after which an entry leaves


@dataclass(eq=False)
class Epic:
    """The epic of --epic and what the watch knows about its candidates."""

    number: int
    repo: Repo  # the epic's repo; its read covers the epic and the derived candidates
    prefix: (
        str | None
    )  # the epic repo's section name: display-name prefix of derived entries
    extras: dict[Key, Entry]  # the --issues entries
    known: dict[Key, Entry] = field(
        default_factory=dict
    )  # every candidate so far, one Entry per issue
    open: list[Entry] = field(
        default_factory=list
    )  # open candidates of the last rebuild
    left: list[Entry] = field(default_factory=list)  # had a your-turn / done event
    noted: bool = False  # the no-candidates note was printed


def candidates(
    cached: Sequence[Mapping[str, Any]], epic_repo: str, epic: int, extra: Iterable[Key]
) -> dict[Key, str | None]:
    """Return the candidates, ref state or None, in source order.

    Args:
        cached: The raw cached issues of the epic's repo
        epic_repo: The epic's ``owner/repo``, any case
        epic: The epic's number
        extra: The --issues entries' keys

    Returns:
        Key -> the ``sub_issues`` ref's state; None for a ``parent`` match and
        the --issues entries. Sub-issue refs first, then parent matches, then
        the --issues entries; never the epic itself.
    """
    home = epic_repo.lower()
    out: dict[Key, str | None] = {}
    epic_raw = next((issue for issue in cached if issue.get("number") == epic), None)
    if epic_raw is not None:
        for ref in epic_raw.get("sub_issues") or []:
            if str(ref["repo_full_name"]).lower() == home:
                out.setdefault((home, ref["number"]), ref["state"])
    for issue in cached:
        parent = issue.get("parent")
        if parent and str(parent["repo"]).lower() == home and parent["number"] == epic:
            out.setdefault((home, issue["number"]), None)
    for repo, number in extra:
        out.setdefault((repo.lower(), number), None)
    out.pop((home, epic), None)
    return out


def setup_epic(
    epic: int, issues: str | None, repo: str | None, job: str | None, cwd: Path
) -> tuple[Epic, WatchList, list[str]]:
    """Build the epic watch: the Epic, an empty WatchList with all repos, and setup_issues' notes.

    The epic resolves like a bare --issues entry. Each repo's ``always`` holds
    the epic and --issues entries of that repo; every ``entries`` list starts
    empty.

    Args:
        epic: --epic, the epic's number
        issues: --issues, extra entries; None without
        repo: --repo, the section for bare entries
        job: --job, else the configured executor job; None when unknown
        cwd: The workspace, for the origin remote of bare entries

    Returns:
        The Epic, the watch list (no entries, all repos), and the ``note:``
        lines to print

    Raises:
        ValueError: With a user-facing message: no GitHub token, or
            setup_issues' errors
    """
    if not get_github_token():
        raise ValueError(
            "--epic: needs a GitHub token: the sub-issues come from the issue cache"
        )
    text = ",".join([str(epic), *([issues] if issues else [])])
    watch_list, notes = setup_issues(text, repo, job, cwd)
    epic_entry, extras = watch_list.entries[0], watch_list.entries[1:]
    repo_of = {id(e): r for r in watch_list.repos for e in r.entries}
    epic_repo = repo_of[id(epic_entry)]
    extra_keys = {(repo_of[id(e)].name.lower(), e.issue): e for e in extras}
    for r in watch_list.repos:
        r.always = [e.issue for e in r.entries]
        r.entries.clear()
    return (
        Epic(epic, epic_repo, epic_entry.prefix, extra_keys),
        WatchList([], watch_list.repos),
        notes,
    )


class Rebuilt(NamedTuple):
    """What one rebuild of the watched set found."""

    joined: list[Entry]  # joined by this rebuild (the caller runs check_labels on them)
    pattern: re.Pattern[str]  # combined_pattern(epic.open) or NEVER
    end: bool  # RESULT: done <epic>
    note: str | None  # the one-time no-candidates note


def _repo_of(repos: list[Repo], key: Key | None) -> Repo | None:
    """Return the Repo of a key: the one whose lower-cased name is the key's repo."""
    if key is None:
        return None
    return next((r for r in repos if r.name.lower() == key[0]), None)


def _cached(repo: Repo | None) -> Sequence[Mapping[str, Any]]:
    """Return the raw cached issues of the repo's last read; empty without one."""
    return repo.last.cached if repo is not None and repo.last is not None else []


def _raw(repo: Repo | None, number: int) -> Mapping[str, Any] | None:
    """Return the cached issue ``number`` of the repo's last read; None when not cached."""
    return next((i for i in _cached(repo) if i.get("number") == number), None)


def _key_of(epic: Epic, entry: Entry) -> Key | None:
    """Return the key of a candidate's entry; None for an entry the epic does not know."""
    for table in (epic.known, epic.extras):
        for key, known in table.items():
            if known is entry:
                return key
    return None


def _join(entry: Entry, repo: Repo, entries: list[Entry], now: float) -> None:
    """Add an entry to the watched set: the watch list and its repo's entries."""
    entry.missing = False
    entry.last_active = now
    entries.append(entry)
    repo.entries.append(entry)


def _joins_at(
    labels: Labels, status: list[str] | None, shown: list[str] | None
) -> bool:
    """Return whether a candidate at ``status`` joins: one bot or follow-up label, not the shown one."""
    if not status or len(status) != 1 or status == shown:
        return False
    label = labels.workflow.get(status[0], {})
    return label.get("category") in KEEP_WATCHING or bool(label.get("bots_follow_up"))


def _merged(labels: Labels, raw: Mapping[str, Any]) -> bool:
    """Return whether a cached issue carries the merged status label."""
    return any(
        labels.workflow.get(name, {}).get("internal_id") == "merged"
        for name in raw.get("labels") or []
    )


def _no_candidates_note(epic: Epic) -> str:
    """Return the no-candidates note, naming a cache without sub-issue fields."""
    note = f"note: epic #{epic.number}: no sub-issues found; watching on"
    if not any("sub_issues" in i or "parent" in i for i in _cached(epic.repo)):
        note += (
            "; the issue cache has no sub_issues / parent fields "
            "(mcp-workspace older than #453?)"
        )
    return note


def _leave(
    epic: Epic, entries: list[Entry], repos: list[Repo], found: Mapping[Key, Any]
) -> None:
    """Drop the left entries and the non-candidates from the watched set.

    A non-candidate's ``shown`` is reset, so it can rejoin at any label later;
    a left entry keeps it and rejoins only at another label.
    """
    for entry in list(entries):
        key = _key_of(epic, entry)
        candidate = key is not None and key in found
        if candidate and entry not in epic.left:
            continue
        entries.remove(entry)
        repo = _repo_of(repos, key)
        if repo is not None and entry in repo.entries:
            repo.entries.remove(entry)
        if not candidate:
            entry.shown = None
    epic.left.clear()


def rebuild(
    epic: Epic, entries: list[Entry], repos: list[Repo], labels: Labels, now: float
) -> Rebuilt:
    """Rebuild the watched set from the repos' last reads.

    Leaves: the entries with a your-turn / done event, and the non-candidates.
    Joins: an open candidate whose current status is one bot label or a
    follow-up label, other than the label it was last shown at.

    Args:
        epic: The epic; its known, open, left and noted are updated
        entries: The watched entries, changed in place
        repos: All repos; their entries are changed in place
        labels: Result of load_labels
        now: The watch's monotonic clock, the joined entries' idle start

    Returns:
        The joined entries, the Jenkins pattern of the open candidates, whether
        the epic is done (closed, or every candidate closed or merged), and the
        one-time no-candidates note
    """
    last = epic.repo.last
    found = candidates(
        last.cached if last else [], epic.repo.name, epic.number, epic.extras
    )
    _leave(epic, entries, repos, found)
    joined: list[Entry] = []
    still_open: list[Entry] = []
    finished: list[bool] = []
    for key, ref_state in found.items():
        entry = epic.known.setdefault(
            key,
            epic.extras.get(key) or Entry(str(key[1]), key[1], prefix=epic.prefix),
        )
        repo = _repo_of(repos, key)
        raw = _raw(repo, key[1])
        closed = (raw.get("state") if raw is not None else ref_state) == "closed"
        finished.append(closed or (raw is not None and _merged(labels, raw)))
        if closed:
            continue
        still_open.append(entry)
        if entry in entries or raw is None or repo is None:
            continue
        try:
            read = issue_read(raw, repo.last.read_at if repo.last else None)
        except (KeyError, ValueError, TypeError):
            continue
        status = current_status(entry.log_label, entry.log_end, read)
        if _joins_at(labels, status, entry.shown):
            entry.last_read = read
            _join(entry, repo, entries, now)
            joined.append(entry)
    # A known candidate that left the cache (a full refresh lists only open
    # issues) is closed: it counts as finished.
    gone = [
        key
        for key in epic.known
        if key not in found
        and key not in epic.extras
        and _raw(_repo_of(repos, key), key[1]) is None
    ]
    epic.open = still_open
    epic_raw = _raw(epic.repo, epic.number)
    epic_closed = epic_raw is not None and epic_raw.get("state") == "closed"
    end = last is not None and (epic_closed or (bool(found or gone) and all(finished)))
    note = None
    if last is not None and not found and not gone and not epic.noted:
        epic.noted = True
        note = _no_candidates_note(epic)
    return Rebuilt(joined, combined_pattern(still_open) or NEVER, end, note)


def join_builds(
    epic: Epic,
    entries: list[Entry],
    repos: list[Repo],
    builds: list[BuildInfo],
    previous: list[BuildInfo],
    now: float,
) -> list[Entry]:
    """Join the open candidates with a new build in the Jenkins listing.

    Only a build ``previous`` lacks counts: a status change of a build listed
    before (e.g. running -> finished) must not bring back a candidate that left.

    Args:
        epic: The epic; its open candidates may join
        entries: The watched entries, changed in place
        repos: All repos; their entries are changed in place
        builds: The listed builds (new or changed)
        previous: The builds of the previous listing
        now: The watch's monotonic clock, the joined entries' idle start

    Returns:
        The joined entries, in listing order
    """
    joined: list[Entry] = []
    for build in unseen(previous, builds):
        entry = entry_of(build, epic.open)
        if entry is None or entry in entries:
            continue
        repo = _repo_of(repos, _key_of(epic, entry))
        if repo is None:
            continue
        _join(entry, repo, entries, now)
        joined.append(entry)
    return joined


def fresh(entry: Entry, key: tuple[object, ...]) -> bool:
    """Return whether the event key is new for the entry, and remember it."""
    if key in entry.reported:
        return False
    entry.reported.add(key)
    return True


def report(
    epic: Epic, name: str, hit: Iterable[Entry], newest: Callable[[Entry], int | None]
) -> list[Entry]:
    """Return the hit entries whose event is new (once per entry state).

    your-turn / done entries are added to epic.left also when their event is not new.

    Args:
        epic: The epic; its left list is updated
        name: The event, e.g. "problem" or "your-turn"
        hit: The entries the event is about
        newest: Entry -> number of its newest build, None without one

    Returns:
        The entries to print the event for, in ``hit`` order
    """
    out: list[Entry] = []
    for entry in hit:
        if name in LEAVING and entry not in epic.left:
            epic.left.append(entry)
        if fresh(entry, (name, tuple(entry.shown or ()), newest(entry))):
            out.append(entry)
    return out


def event_line(name: str, entry: Entry, detail: str) -> str:
    """Return "EVENT: <name> <entry.name><detail>"; the caller appends the listed suffix."""
    return f"EVENT: {name} {entry.name}{detail}"


def heartbeat_key(
    build: BuildInfo, utcnow: datetime, report_minutes: float
) -> tuple[object, ...] | None:
    """Return the build's heartbeat key once it ran --report minutes from its start, else None."""
    elapsed = (utcnow - build.timestamp) // timedelta(minutes=report_minutes)
    return ("heartbeat", build.number, elapsed) if elapsed >= 1 else None


def waiting_key(
    entry: Entry, utcnow: datetime, idle_minutes: float
) -> tuple[object, ...] | None:
    """Return the entry's waiting key once it is due and not yet reported, else None. Records nothing.

    The key holds the wait's start: ``Entry.reported`` lasts the whole run, so a
    later wait at the same label gets a new key.
    """
    if not (entry.wait_reason and entry.shown and entry.status_first_seen_at):
        return None
    if utcnow - entry.status_first_seen_at < timedelta(minutes=idle_minutes):
        return None
    key = ("waiting", entry.shown[0], entry.status_first_seen_at)
    return None if key in entry.reported else key


def waiting_detail(entry: Entry, epic_running: int, job_running: int) -> str:
    """Return " <label> (<wait reason>; running builds: epic E, executor job X)"."""
    label = entry.shown[0] if entry.shown else ""
    return (
        f" {label} ({entry.wait_reason}; running builds: "
        f"epic {epic_running}, executor job {job_running})"
    )


def unseen(previous: list[BuildInfo], current: list[BuildInfo]) -> list[BuildInfo]:
    """Return the listed builds previous lacks (by job path and number): the baseline after a pattern change."""
    seen = {(b.job_path, b.number) for b in previous}
    return [b for b in current if (b.job_path, b.number) not in seen]


def no_news(
    previous: list[BuildInfo],
    current: list[BuildInfo],
    before: re.Pattern[str] | None,
    listed_at: datetime | None,
) -> list[BuildInfo]:
    """Return the builds first listed under a new pattern that count as already seen.

    A build the pattern ``before`` matched that started after the previous
    listing is a new build of a watched entry or candidate: it stays news
    (problem, join). Any other build ``previous`` lacks was only outside that
    listing: a candidate new to the pattern, or an older build a narrower
    pattern brings back into the --limit window.

    Args:
        previous: The builds of the previous listing
        current: The first listing under the new pattern
        before: The pattern of the previous listing; None when unknown
        listed_at: When the previous listing was asked for; None when unknown
    """

    def new(build: BuildInfo) -> bool:
        matched = before is not None and before.search(build.display_name)
        return bool(matched) and listed_at is not None and build.timestamp >= listed_at

    return [b for b in unseen(previous, current) if not new(b)]
