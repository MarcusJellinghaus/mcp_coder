"""Epic mode of the watcher's --epic: the watch list derived from an epic.

The candidates of epic N are its sub-issues in the epic's repo: the refs in the
epic's cached ``sub_issues``, then the cached issues whose ``parent`` is the
epic (a fallback for a cache without ``sub_issues``), then the --issues
entries. Sub-issues of other repos are ignored: those come via --issues. The
epic itself is never a candidate. Each candidate is an ``Entry`` for the whole
run; the watched entries are the candidates that currently need watching.

Pure: no printing, no clock. Never import watch here: that import would be
circular.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mcp_coder.mcp_workspace_github import get_github_token

from .watch_issues import Entry, Repo, WatchList, setup_issues

Key = tuple[str, int]  # (lower-cased "owner/repo", issue number)
NEVER = re.compile(r"(?!)")  # a Jenkins name pattern that matches no build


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
