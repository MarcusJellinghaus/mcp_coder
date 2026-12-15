"""Tests for hub.core.sources.pr_health: the ``keys`` and ``select`` switches."""

from __future__ import annotations

from mcp_coder.hub.core.model import IssueKey, LinkIndex
from mcp_coder.hub.core.sources.pr_health import PrHealthSource
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.core.sources.test_pr_health import (
    CODE_REVIEW,
    PR_CREATED,
    REPO,
    Env,
    _ctx,
    _issue,
)
from tests.hub.core.sources.test_pr_health import fixture_env as fixture_env
from tests.hub.fakes import FakeClock


def _has_pr_created(key: IssueKey, issue: IssueData) -> bool:
    del key
    return PR_CREATED in issue["labels"]


def test_keys_replace_the_displayed_rows(env: Env) -> None:
    issues = dict([_issue(1), _issue(2)])
    source = PrHealthSource(clock=FakeClock(), keys=lambda: frozenset({(REPO, 1)}))

    result = source.poll(_ctx(issues, {(REPO, 2)}))

    assert set(result.facts) == {(REPO, 1)}
    assert env.assessed() == [1]


def test_keys_still_skip_closed_issues_and_parents(env: Env) -> None:
    issues = dict([_issue(1), _issue(2, state="closed"), _issue(3)])
    links = LinkIndex(is_parent=frozenset({(REPO, 3)}))
    source = PrHealthSource(clock=FakeClock(), keys=lambda: frozenset(issues))

    result = source.poll(_ctx(issues, set(), links=links))

    assert set(result.facts) == {(REPO, 1)}
    assert env.assessed() == [1]


def test_select_is_re_evaluated_on_every_poll(env: Env) -> None:
    key = (REPO, 1)
    source = PrHealthSource(
        clock=FakeClock(), keys=lambda: frozenset({key}), select=_has_pr_created
    )

    first = source.poll(_ctx(dict([_issue(1, CODE_REVIEW)]), set()))
    assert not first.facts
    assert not env.assessed()

    second = source.poll(_ctx(dict([_issue(1, PR_CREATED)]), set()))
    assert set(second.facts) == {key}
    assert env.assessed() == [1]


def test_empty_keys_assess_nothing(env: Env) -> None:
    source = PrHealthSource(clock=FakeClock(), keys=frozenset)

    result = source.poll(_ctx(dict([_issue(1)])))

    assert not result.facts
    assert not env.assessed()
