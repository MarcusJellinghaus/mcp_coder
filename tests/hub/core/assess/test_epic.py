"""Tests for hub.core.assess.epic: ``EpicContributor``."""

from __future__ import annotations

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.epic import EpicContributor
from mcp_coder.hub.core.model import LinkIndex
from tests.hub.builders import DEFAULT_REPO, make_context, make_issue, make_row_facts

KEY = (DEFAULT_REPO, 1)
OTHER = (DEFAULT_REPO, 2)


def _why(links: LinkIndex) -> list[str]:
    draft = RowDraft()
    EpicContributor().contribute(
        make_row_facts(make_issue(1)), make_context(links=links), draft
    )
    return draft.why


def test_contributor_spec() -> None:
    contributor = EpicContributor()
    assert (contributor.name, contributor.order) == ("epic", 200)


def test_progress_line() -> None:
    assert _why(LinkIndex(progress={KEY: (3, 10)})) == ["epic: 3/10 done"]


def test_next_in_epic_line() -> None:
    assert _why(LinkIndex(next_in_epic=frozenset({KEY}))) == ["next in epic"]


def test_both_lines_progress_first() -> None:
    links = LinkIndex(progress={KEY: (0, 2)}, next_in_epic=frozenset({KEY}))
    assert _why(links) == ["epic: 0/2 done", "next in epic"]


def test_no_lines() -> None:
    assert not _why(LinkIndex())


def test_other_keys_add_no_lines() -> None:
    links = LinkIndex(progress={OTHER: (1, 2)}, next_in_epic=frozenset({OTHER}))
    assert not _why(links)
