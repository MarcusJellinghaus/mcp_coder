"""Tests for hub.core.assess.relations: ``RelationsContributor``."""

from __future__ import annotations

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.relations import (
    RELATIONS,
    Relation,
    RelationsContributor,
)
from mcp_coder.hub.core.model import IssueKey, LinkIndex
from tests.hub.conftest import DEFAULT_REPO, make_context, make_issue, make_row_facts

KEY = (DEFAULT_REPO, 1)
PARENT = (DEFAULT_REPO, 10)
BLOCKER = (DEFAULT_REPO, 2)
BLOCKED = (DEFAULT_REPO, 3)
FOREIGN = ("owner/other", 4)
GROUP = (DEFAULT_REPO, 10)
OTHER_GROUP = (DEFAULT_REPO, 99)


def _relations(links: LinkIndex) -> tuple[Relation, ...] | None:
    draft = RowDraft()
    RelationsContributor().contribute(
        make_row_facts(make_issue(1)), make_context(links=links), draft
    )
    value = draft.cells.get(RELATIONS.name)
    assert value is None or isinstance(value, tuple)
    return value


def _components(*keys: IssueKey, group: IssueKey = GROUP) -> dict[IssueKey, IssueKey]:
    return dict.fromkeys(keys, group)


def test_contributor_spec() -> None:
    contributor = RelationsContributor()
    assert (contributor.name, contributor.order) == ("relations", 160)


def test_sub_issue_in_the_same_component() -> None:
    links = LinkIndex(components=_components(KEY, PARENT), epics={PARENT: (KEY,)})
    assert _relations(links) == (Relation("↳", PARENT, "↳ sub-issue of #10"),)


def test_blocker_in_another_component_gives_nothing() -> None:
    components = {**_components(KEY), BLOCKER: OTHER_GROUP}
    links = LinkIndex(components=components, open_blockers={KEY: (BLOCKER,)})
    assert _relations(links) is None


def test_uncached_blocker_gives_nothing() -> None:
    links = LinkIndex(components=_components(KEY), open_blockers={KEY: (BLOCKER,)})
    assert _relations(links) is None


def test_row_outside_any_component_gives_nothing() -> None:
    links = LinkIndex(components=_components(PARENT), epics={PARENT: (KEY,)})
    assert _relations(links) is None


def test_blocks() -> None:
    links = LinkIndex(components=_components(KEY, BLOCKED), blocking={KEY: (BLOCKED,)})
    assert _relations(links) == (Relation("⇠", BLOCKED, "⇠ blocks #3"),)


def test_foreign_repo_reference_names_the_repo() -> None:
    links = LinkIndex(
        components=_components(KEY, FOREIGN), open_blockers={KEY: (FOREIGN,)}
    )
    assert _relations(links) == (
        Relation("⇢", FOREIGN, "⇢ blocked by #4 (owner/other)"),
    )


def test_several_relations_in_symbol_order() -> None:
    links = LinkIndex(
        components=_components(KEY, PARENT, BLOCKER, BLOCKED),
        epics={PARENT: (KEY,)},
        open_blockers={KEY: (BLOCKER,)},
        blocking={KEY: (BLOCKED,)},
    )
    relations = _relations(links)
    assert relations is not None
    assert [r.symbol for r in relations] == ["↳", "⇢", "⇠"]
    assert [r.other for r in relations] == [PARENT, BLOCKER, BLOCKED]
