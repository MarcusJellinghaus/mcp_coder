"""Tests for hub.core.assess.epic: ``EpicContributor``."""

from __future__ import annotations

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.epic import PROGRESS, EpicContributor, progress_text
from mcp_coder.hub.core.model import LinkIndex
from tests.hub.builders import DEFAULT_REPO, make_context, make_issue, make_row_facts

KEY = (DEFAULT_REPO, 1)
OTHER = (DEFAULT_REPO, 2)


def _draft(links: LinkIndex) -> RowDraft:
    draft = RowDraft()
    EpicContributor().contribute(
        make_row_facts(make_issue(1)), make_context(links=links), draft
    )
    return draft


def _why(links: LinkIndex) -> list[str]:
    return _draft(links).why


def test_progress_cell_set_for_a_listed_parent() -> None:
    draft = _draft(LinkIndex(progress={KEY: (2, 5)}))
    assert draft.cells == {PROGRESS.name: (2, 5)}


def test_progress_cell_unset_without_listed_sub_issues() -> None:
    assert PROGRESS.name not in _draft(LinkIndex()).cells
    assert PROGRESS.name not in _draft(LinkIndex(progress={OTHER: (1, 2)})).cells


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


def test_progress_text() -> None:
    assert progress_text(2, 5) == "(2/5)"
