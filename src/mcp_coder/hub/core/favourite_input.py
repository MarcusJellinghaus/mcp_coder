"""Parse the Add favourite… dialog's text into an issue key.

Pure: no Qt, no GitHub request. Accepted forms: ``123`` / ``#123`` (the
default repo), ``repo#123`` (a shown repo's section name or repo part),
``owner/repo#123`` and ``https://github.com/<owner>/<repo>/issues/<n>``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from urllib.parse import urlsplit

from mcp_coder.mcp_workspace_github import IssueData

from .model import IssueKey
from .repos import RepoRef

_SHORT_FORM = re.compile(r"(?:(?P<repo>[^#\s]+)#|#)?(?P<num>[0-9]+)")
_NUMBER = re.compile(r"[0-9]+")
_GITHUB_HOST = "github.com"


def parse_issue_input(
    text: str, shown: Sequence[RepoRef], default: RepoRef | None
) -> IssueKey | str:
    """Return the issue key ``text`` names, or an error message.

    Repos are matched casefolded against ``shown`` only; an ``owner/repo``
    that matches none is returned as typed, so the lookup reports it as not
    found. The issue number must be a positive integer.
    """
    text = text.strip()
    not_an_issue = f"not an issue: '{text}'"
    if text.casefold().startswith(("http://", "https://")):
        return _parse_url(text, shown, not_an_issue)
    match = _SHORT_FORM.fullmatch(text)
    if match is None or int(match["num"]) <= 0:
        return not_an_issue
    number = int(match["num"])
    repo = match["repo"]
    if repo is None:
        if default is None:
            return "no repo selected"
        return (default.full_name, number)
    if "/" in repo:
        full_name = _full_name(repo, shown)
        return not_an_issue if full_name is None else (full_name, number)
    return _match_short(repo, shown, number)


def lookup_message(key: IssueKey, issues: Mapping[IssueKey, IssueData]) -> str | None:
    """Return ``None`` when ``key`` is an open cached issue, else why it isn't added.

    Not found covers a repo that is not configured or hidden, a pull request
    number, and an issue closed before the last full refresh (full refreshes
    list open issues only).
    """
    full_name, number = key
    issue = issues.get(key)
    if issue is None:
        return f"#{number} not found in {full_name}"
    if issue["state"] != "open":
        return f"#{number} is closed — not added"
    return None


def _parse_url(
    text: str, shown: Sequence[RepoRef], not_an_issue: str
) -> IssueKey | str:
    """Return the key of a GitHub issue URL, or an error message."""
    url = urlsplit(text)
    if (url.hostname or "").casefold() != _GITHUB_HOST:
        return not_an_issue
    parts = url.path.strip("/").split("/")
    if len(parts) >= 3 and parts[2] == "pull":
        return "pull requests can't be added"
    if (
        len(parts) != 4
        or parts[2] != "issues"
        or not _NUMBER.fullmatch(parts[3])
        or int(parts[3]) <= 0
    ):
        return not_an_issue
    full_name = _full_name(f"{parts[0]}/{parts[1]}", shown)
    return not_an_issue if full_name is None else (full_name, int(parts[3]))


def _full_name(typed: str, shown: Sequence[RepoRef]) -> str | None:
    """Return the shown spelling of ``owner/repo``, ``typed`` if none matches.

    ``None`` when ``typed`` is not exactly one non-empty owner and repo.
    """
    parts = typed.split("/")
    if len(parts) != 2 or not all(parts):
        return None
    folded = typed.casefold()
    for ref in shown:
        if ref.full_name.casefold() == folded:
            return ref.full_name
    return typed


def _match_short(repo: str, shown: Sequence[RepoRef], number: int) -> IssueKey | str:
    """Return the key in the one shown repo named ``repo``, or an error message.

    ``repo`` matches a section name or the repo part of a full name.
    """
    folded = repo.casefold()
    matches = {
        ref.full_name
        for ref in shown
        if ref.name.casefold() == folded
        or ref.full_name.rpartition("/")[2].casefold() == folded
    }
    if not matches:
        return f"unknown repo '{repo}'"
    if len(matches) > 1:
        return f"ambiguous repo '{repo}'"
    return (matches.pop(), number)
