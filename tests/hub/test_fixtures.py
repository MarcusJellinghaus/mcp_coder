"""Tests for the shared hub fixtures in ``tests/hub/conftest.py``."""

from __future__ import annotations

from collections.abc import Callable

from mcp_coder.hub.core.labels import LabelCatalogue
from mcp_coder.hub.core.model import HubSnapshot, RepoName
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import ActionResult
from tests.hub.conftest import (
    FakeActionRunner,
    FakeEngine,
    make_issue,
    make_row,
    make_row_facts,
)


def test_catalogue_fixture(catalogue: LabelCatalogue) -> None:
    assert catalogue.default_status == "status-01:created"
    assert {info.short for info in catalogue.statuses.values()} == {
        "01",
        "01b",
        "02",
        "03",
        "04",
    }


def test_registry_fixture(registry: RepoRegistry) -> None:
    ref = registry.by_full_name("owner/repo")
    assert ref is not None
    assert ref.name == "repo"


def test_row_facts_key_follows_issue_url() -> None:
    facts = make_row_facts(make_issue(3, repo="owner/other"))
    assert facts.key == ("owner/other", 3)
    assert facts.repo.name == "other"


def test_snapshot_builder_derives_issues(
    snapshot_builder: Callable[..., HubSnapshot],
) -> None:
    row = make_row(key=("owner/repo", 4), title="Four")
    snapshot = snapshot_builder(rows=[row])
    assert snapshot.rows == (row,)
    assert snapshot.issues[("owner/repo", 4)]["title"] == "Four"
    assert [node.key for node in snapshot.groups] == [("owner/repo", 4)]


def test_fake_engine_emits_scripted_snapshots_in_order(
    snapshot_builder: Callable[..., HubSnapshot],
) -> None:
    first = snapshot_builder(rows=[make_row(key=("owner/repo", 1))])
    second = snapshot_builder()
    engine = FakeEngine([first, second])
    seen: list[HubSnapshot] = []
    engine.on_snapshot = seen.append
    assert engine.emit_next() is first
    assert engine.emit_next() is second
    assert seen == [first, second]
    assert engine.snapshot is second


def test_fake_engine_run_action_delegates(fake_engine: FakeEngine) -> None:
    assert fake_engine.run_action("refresh").result().ok is False

    runner = FakeActionRunner({"refresh": ActionResult(ok=True, message="done")})
    engine = FakeEngine(runner=runner)
    result = engine.run_action("refresh", ("owner/repo", 1), RepoName("repo"))
    assert result.result() == ActionResult(ok=True, message="done")
    assert runner.calls == [("refresh", ("owner/repo", 1), RepoName("repo"))]
