"""Value types and pure helpers of the open PRs that get rows of their own.

``pr_health`` fills them and re-exports every public name here.
"""

from __future__ import annotations

import inspect
import re
from collections.abc import Mapping
from dataclasses import dataclass

from mcp_coder.mcp_workspace_github import OpenPullRequest, PullRequestManager
from mcp_coder.workflows.pr_health.assess import PrHealth

from ..model import IssueKey, PartKey

UNLINKED_PRS = "unlinked_prs"
"""Selector name of the PR rows picked by the ``prs.unlinked`` setting."""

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
