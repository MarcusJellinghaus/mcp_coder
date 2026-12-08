"""Tests for hub.core.assess.tasks: ``TasksContributor`` and its memo."""

from __future__ import annotations

from collections.abc import Iterable

import pytest

from mcp_coder.hub.core.assess import tasks as tasks_module
from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.tasks import TasksContributor
from mcp_coder.hub.core.model import AssessContext, RowFacts
from mcp_coder.hub.core.tasks import TaskCount, count_tasks
from tests.hub.conftest import make_context, make_issue, make_row_facts

BODY = "- [ ] first\n- [x] second\n- [ ] third\n"


class _Calls:
    """Counts calls of ``count_tasks`` in the contributor module."""

    def __init__(self) -> None:
        self.count = 0

    def __call__(self, body: str) -> TaskCount | None:
        self.count += 1
        return count_tasks(body)


@pytest.fixture(name="calls")
def fixture_calls(monkeypatch: pytest.MonkeyPatch) -> _Calls:
    calls = _Calls()
    monkeypatch.setattr(tasks_module, "count_tasks", calls)
    return calls


def _facts(number: int, body: str) -> RowFacts:
    return make_row_facts({**make_issue(number), "body": body})


def _publish(
    contributor: TasksContributor,
    rows: Iterable[RowFacts],
    ctx: AssessContext | None = None,
) -> list[RowDraft]:
    """Run one publish over ``rows``; return the drafts in row order."""
    ctx = ctx or make_context()
    drafts = []
    for facts in rows:
        draft = RowDraft()
        contributor.contribute(facts, ctx, draft)
        drafts.append(draft)
    return drafts


def test_contributor_spec() -> None:
    contributor = TasksContributor()
    assert (contributor.name, contributor.order) == ("tasks", 130)


def test_body_with_tasks_sets_cell() -> None:
    draft = _publish(TasksContributor(), [_facts(1, BODY)])[0]
    assert draft.cells["tasks"] == count_tasks(BODY)


def test_body_without_tasks_sets_no_cell() -> None:
    draft = _publish(TasksContributor(), [_facts(1, "no tasks here")])[0]
    assert "tasks" not in draft.cells


def test_unchanged_body_is_not_parsed_again(calls: _Calls) -> None:
    contributor = TasksContributor()
    first = _publish(contributor, [_facts(1, BODY)])[0]
    assert calls.count == 1
    second = _publish(contributor, [_facts(1, BODY)])[0]
    assert calls.count == 1
    assert second.cells["tasks"] == first.cells["tasks"]


def test_changed_body_is_parsed_again(calls: _Calls) -> None:
    contributor = TasksContributor()
    _publish(contributor, [_facts(1, BODY)])
    new_body = BODY + "- [ ] fourth\n"
    draft = _publish(contributor, [_facts(1, new_body)])[0]
    assert calls.count == 2
    assert draft.cells["tasks"] == count_tasks(new_body)


def test_rows_of_one_publish_share_the_memo_generation(calls: _Calls) -> None:
    contributor = TasksContributor()
    ctx = make_context()
    _publish(contributor, [_facts(1, BODY)], ctx)
    _publish(contributor, [_facts(2, BODY)], ctx)
    _publish(contributor, [_facts(1, BODY), _facts(2, BODY)])
    assert calls.count == 2


def test_memo_keeps_only_the_latest_publish(calls: _Calls) -> None:
    contributor = TasksContributor()
    _publish(contributor, [_facts(1, BODY), _facts(2, BODY)])
    _publish(contributor, [_facts(1, BODY)])
    assert calls.count == 2
    _publish(contributor, [_facts(2, BODY)])
    assert calls.count == 3


def test_scale_second_publish_parses_nothing(calls: _Calls) -> None:
    contributor = TasksContributor()
    rows = [_facts(n, f"- [ ] task {n}\n- [x] done\n") for n in range(10_000)]
    _publish(contributor, rows)
    assert calls.count == 10_000
    _publish(contributor, rows)
    assert calls.count == 10_000
