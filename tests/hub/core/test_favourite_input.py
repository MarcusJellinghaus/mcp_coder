"""Tests for the Add favourite… input parser and lookup message."""

from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_coder.hub.core.favourite_input import lookup_message, parse_issue_input
from mcp_coder.hub.core.model import IssueKey, RepoName
from tests.hub.builders import make_issue, make_repo_ref

ALPHA = make_repo_ref("Alpha", 0)
BETA = make_repo_ref("beta", 1)
SHOWN = (ALPHA, BETA)


@pytest.mark.parametrize("text", ["123", "#123", " 123 ", "\t#123\n"])
def test_number_uses_default_repo(text: str) -> None:
    assert parse_issue_input(text, SHOWN, BETA) == ("owner/beta", 123)


def test_number_without_default_is_an_error() -> None:
    assert parse_issue_input("123", SHOWN, None) == "no repo selected"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Alpha#7", ("owner/Alpha", 7)),
        ("alpha#7", ("owner/Alpha", 7)),
        ("BETA#8", ("owner/beta", 8)),
    ],
)
def test_short_repo_matches_section_name(text: str, expected: IssueKey) -> None:
    assert parse_issue_input(text, SHOWN, None) == expected


def test_short_repo_matches_repo_part_of_full_name() -> None:
    ref = replace(make_repo_ref("gamma"), full_name="owner/Delta")
    assert parse_issue_input("delta#4", (ALPHA, ref), None) == ("owner/Delta", 4)


def test_short_repo_matching_section_and_repo_part_of_one_ref() -> None:
    assert parse_issue_input("alpha#4", (ALPHA,), ALPHA) == ("owner/Alpha", 4)


def test_short_repo_unknown_is_an_error() -> None:
    assert parse_issue_input("zeta#4", SHOWN, ALPHA) == "unknown repo 'zeta'"


def test_short_repo_ambiguous_is_an_error() -> None:
    other = replace(
        make_repo_ref("other"), name=RepoName("other"), full_name="someone/alpha"
    )
    assert (
        parse_issue_input("alpha#4", (ALPHA, other), None) == "ambiguous repo 'alpha'"
    )


def test_short_repo_only_matches_shown_refs() -> None:
    assert parse_issue_input("beta#4", (ALPHA,), ALPHA) == "unknown repo 'beta'"


def test_full_name_maps_to_registry_spelling() -> None:
    assert parse_issue_input("OWNER/alpha#9", SHOWN, None) == ("owner/Alpha", 9)


def test_full_name_unknown_is_kept_as_typed() -> None:
    assert parse_issue_input("Some/Repo#9", SHOWN, None) == ("Some/Repo", 9)


@pytest.mark.parametrize(
    "text",
    [
        "https://github.com/owner/alpha/issues/12",
        "https://github.com/owner/alpha/issues/12#issuecomment-1",
        "https://github.com/owner/alpha/issues/12?x=1",
        "https://github.com/owner/alpha/issues/12/",
        "http://GitHub.com/owner/alpha/issues/12",
        " https://github.com/owner/alpha/issues/12 ",
    ],
)
def test_issue_url(text: str) -> None:
    assert parse_issue_input(text, SHOWN, None) == ("owner/Alpha", 12)


def test_issue_url_of_unknown_repo_is_kept_as_typed() -> None:
    text = "https://github.com/Some/Repo/issues/3"
    assert parse_issue_input(text, SHOWN, None) == ("Some/Repo", 3)


@pytest.mark.parametrize(
    "text",
    [
        "https://github.com/owner/alpha/pull/12",
        "https://github.com/owner/alpha/pull/12/files",
    ],
)
def test_pull_request_url_is_refused(text: str) -> None:
    assert parse_issue_input(text, SHOWN, ALPHA) == "pull requests can't be added"


@pytest.mark.parametrize(
    "text",
    [
        "https://gitlab.com/owner/alpha/issues/12",
        "https://github.com/owner/alpha/issues/0",
        "https://github.com/owner/alpha/issues/x",
        "https://github.com/owner/alpha",
        "https://github.com/owner/alpha/issues/12/extra",
    ],
)
def test_other_urls_are_refused(text: str) -> None:
    assert parse_issue_input(text, SHOWN, ALPHA) == f"not an issue: '{text}'"


@pytest.mark.parametrize(
    "text",
    ["abc", "#", "#0", "0", "owner/repo#x", "", "a/b/c#1", "/repo#1", "12 34", "١٢"],
)
def test_garbage_is_refused(text: str) -> None:
    assert parse_issue_input(text, SHOWN, ALPHA) == f"not an issue: '{text}'"


def test_lookup_open_issue_returns_none() -> None:
    issues = {("owner/Alpha", 5): make_issue(5, repo="owner/Alpha")}
    assert lookup_message(("owner/Alpha", 5), issues) is None


def test_lookup_closed_issue() -> None:
    issues = {("owner/Alpha", 5): make_issue(5, repo="owner/Alpha", state="closed")}
    assert lookup_message(("owner/Alpha", 5), issues) == "#5 is closed — not added"


def test_lookup_missing_issue() -> None:
    assert lookup_message(("Some/Repo", 5), {}) == "#5 not found in Some/Repo"
