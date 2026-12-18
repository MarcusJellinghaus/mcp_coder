"""Value types and pure helpers of the open PRs that get rows of their own.

``pr_health`` fills them and re-exports every public name here.
"""

from __future__ import annotations

import inspect
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from mcp_coder.mcp_workspace_github import OpenPullRequest, PullRequestManager
from mcp_coder.workflows.pr_health.assess import PrHealth

from ..favourite_entries import parse_stored
from ..model import IssueKey, PartKey

if TYPE_CHECKING:
    from ..settings import Settings

UNLINKED_PRS = "unlinked_prs"
"""Selector name of the PR rows picked by the ``prs.unlinked`` setting."""

COMMENTS_HANDLED_KEY = "prs.comments_handled"
"""Settings path of the handled watermarks: casefolded ``owner/repo#N`` → UTC ISO time."""

_BRANCH_ISSUE = re.compile(r"(?:^|/)(\d+)[-_]")


@dataclass(frozen=True)
class PrRowData:  # pylint: disable=too-many-instance-attributes
    """One open PR that gets a row of its own.

    ``key`` is the canonical ``(owner/repo, PR number)``. ``selected_by`` holds
    ``UNLINKED_PRS`` when the setting picks the PR and is empty for a PR
    collected only because it is a local favourite; the favourite selector is
    added from the current settings when rows are built. ``for_issues`` are the
    cached issues of the same repo that the PR's branch or closing references
    name.
    """

    key: IssueKey
    title: str
    url: str
    author: str | None
    assignees: tuple[str, ...]
    draft: bool
    head_branch: str
    selected_by: tuple[str, ...]
    for_issues: tuple[int, ...]
    health: PrHealth | None
    error: str | None
    same_repo: bool = False
    """The PR's head branch is in the base repo (``head_label`` owner); fork or unknown → False."""
    requested_reviewers: tuple[str, ...] = ()
    """Logins of the PR's requested reviewers."""


@dataclass(frozen=True)
class OpenPrs:
    """The PR rows of one ``pr_health`` run.

    ``rows`` are ordered by repo order, then PR number. ``open_numbers`` maps a
    casefolded ``owner/repo`` to its open PR numbers, only for repos whose list
    was fetched without error this run.
    """

    rows: tuple[PrRowData, ...]
    open_numbers: Mapping[str, frozenset[int]]


OPEN_PRS: PartKey[OpenPrs] = PartKey("open_prs")


def is_mine(pr: OpenPullRequest, me: str | None) -> bool:
    """Return whether ``me`` authored the PR, is assigned or is a requested reviewer.

    Compared casefolded; ``me`` unknown is never mine.
    """
    if not me:
        return False
    wanted = me.casefold()
    logins = [pr["user"], *pr.get("assignees", []), *pr.get("requested_reviewers", [])]
    return any(login is not None and login.casefold() == wanted for login in logins)


def is_same_repo(pr: OpenPullRequest, owner: str) -> bool:
    """Return whether the PR's head branch lives in the base repo.

    Compares the owner part of ``head_label`` (``owner:branch``) casefolded with
    ``owner``; a missing or malformed label counts as a fork.
    """
    label = pr.get("head_label") or ""
    head_owner, sep, _ = label.partition(":")
    return bool(sep) and head_owner.casefold() == owner.casefold()


def branch_issue_numbers(branch: str) -> set[int]:
    """Return the numbers that start a segment of a branch name (``1631-fix``, ``x/7_y``)."""
    return {int(number) for number in _BRANCH_ISSUE.findall(branch)}


def closing_issue_numbers(manager: PullRequestManager, number: int) -> tuple[int, ...]:
    """Return the issue numbers PR ``number``'s closing references name.

    Raises instead of answering ``()`` when the lookup fails, so a failure is
    not memoised as "no closing references". ``get_closing_issue_numbers``'s
    error decorator turns every error but a rate limit, 401 or 403 into
    ``[]``, so its undecorated function is called.

    Raises:
        Exception: Whatever the GraphQL request or reading its answer raises.
    """  # noqa: DOC502 - raised by the undecorated manager method
    method = inspect.unwrap(type(manager).get_closing_issue_numbers)
    return tuple(method(manager, number))


def _stored_key(key: IssueKey) -> str:
    """Return the casefolded stored form ``owner/repo#N`` of a PR key."""
    return f"{key[0]}#{key[1]}".casefold()


def clean_comments_handled(raw: object) -> dict[str, str]:
    """Return the ``str`` → ``str`` entries of ``raw`` whose key parses as ``owner/repo#N``.

    Anything but a dict reads as empty.
    """
    if not isinstance(raw, Mapping):
        return {}
    return {
        k: v
        for k, v in raw.items()
        if isinstance(k, str) and isinstance(v, str) and parse_stored(k) is not None
    }


def comments_handled_at(settings: Settings, key: IssueKey) -> str | None:
    """Return the stored handled watermark of PR ``key`` (casefolded lookup); None = none."""
    stored = clean_comments_handled(settings.get(COMMENTS_HANDLED_KEY, {}))
    wanted = _stored_key(key)
    for k, v in stored.items():
        if k.casefold() == wanted:
            return v
    return None


def mark_comments_handled(old: object, key: IssueKey, now: datetime) -> dict[str, str]:
    """Return the cleaned map with ``key`` set to ``now`` as UTC ISO, seconds precision.

    Seconds precision matches GitHub's ``created_at``, so the watermark compares
    with comment times as a string. Any other spelling of ``key`` is dropped.
    """
    stored = _stored_key(key)
    kept = {
        k: v for k, v in clean_comments_handled(old).items() if k.casefold() != stored
    }
    kept[stored] = now.astimezone(UTC).isoformat(timespec="seconds")
    return kept


def prune_comments_handled(
    stored: Mapping[str, str], open_prs: Mapping[str, frozenset[int]]
) -> dict[str, str]:
    """Return the entries to keep: drop one only when its repo's open-PR list lacks the number.

    ``open_prs`` maps a casefolded ``owner/repo`` to its open PR numbers, only
    for repos whose list was fetched; without a list an entry is kept, as is a
    malformed one.
    """
    kept: dict[str, str] = {}
    for k, v in stored.items():
        parsed = parse_stored(k)
        numbers = open_prs.get(parsed[0].casefold()) if parsed is not None else None
        if parsed is None or numbers is None or parsed[1] in numbers:
            kept[k] = v
    return kept
