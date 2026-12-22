"""Tests for the shared hub fixtures in ``tests/hub/conftest.py``.

Also covers the helpers in ``tests/hub/builders.py`` and ``tests/hub/fakes.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.filters import Filters
from mcp_coder.hub.core.model import HubSnapshot, RepoName
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.services.issue_timeline.build_phases import BuildPhases
from tests.hub.builders import NOW, make_issue, make_row, make_row_facts
from tests.hub.fakes import FakeActionRunner, FakeEngine


def test_catalogue_fixture(catalogue: LabelCatalogue) -> None:
    assert catalogue.default_status == "status-01:created"
    assert {info.short for info in catalogue.statuses.values()} == {
        "01",
        "01b",
        "02",
        "03",
        "04",
        "06f",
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
    snapshot_builder: Callable[..., HubSnapshot], tmp_path: Path
) -> None:
    first = snapshot_builder(rows=[make_row(key=("owner/repo", 1))])
    second = snapshot_builder()
    engine = FakeEngine([first, second], settings_path=tmp_path / "hub.json")
    seen: list[HubSnapshot] = []
    engine.on_snapshot = seen.append
    assert engine.emit_next() is first
    assert engine.emit_next() is second
    assert seen == [first, second]
    assert engine.snapshot is second


def test_fake_engine_run_action_delegates(
    fake_engine: FakeEngine, tmp_path: Path
) -> None:
    assert fake_engine.run_action("refresh").result().ok is False

    runner = FakeActionRunner({"refresh": ActionResult(ok=True, message="done")})
    engine = FakeEngine(runner=runner, settings_path=tmp_path / "other.json")
    result = engine.run_action("refresh", ("owner/repo", 1), RepoName("repo"))
    assert result.result() == ActionResult(ok=True, message="done")
    assert runner.calls == [("refresh", ("owner/repo", 1), RepoName("repo"))]


def test_fake_engine_defaults(fake_engine: FakeEngine) -> None:
    assert fake_engine.columns == tuple(COLUMNS)
    assert not fake_engine.log_handlers
    assert fake_engine.started is False
    assert fake_engine.stopped is False


def test_fake_engine_set_filters_writes_store(fake_engine: FakeEngine) -> None:
    filters = Filters(show_bot=False)
    future = fake_engine.set_filters(filters)
    assert future.done()
    assert future.result() is None
    assert fake_engine.filters_set == [filters]
    assert fake_engine.settings.get("filters.show_bot") is False
    assert fake_engine.settings.get("filters.show_human") is True


def test_fake_engine_set_view_mode_writes_store(fake_engine: FakeEngine) -> None:
    future = fake_engine.set_view_mode("all")
    assert future.done()
    assert future.result() is None
    assert fake_engine.view_modes_set == ["all"]
    assert fake_engine.settings.get("view_mode") == "all"


def test_fake_engine_start_and_stop(fake_engine: FakeEngine) -> None:
    fake_engine.start()
    assert fake_engine.started is True
    fake_engine.stop()
    assert fake_engine.stopped is True


def test_fake_engine_set_local_favourite_writes_store(fake_engine: FakeEngine) -> None:
    seen: list[HubSnapshot] = []
    fake_engine.on_snapshot = seen.append
    future = fake_engine.set_local_favourite(("owner/repo", 3), True)
    assert future.done()
    assert future.result() is None
    assert fake_engine.settings.get("favourites.local") == ["owner/repo#3"]
    fake_engine.set_local_favourite(("owner/repo", 3), False)
    assert fake_engine.settings.get("favourites.local") == []
    assert fake_engine.local_favourites_set == [
        (("owner/repo", 3), True),
        (("owner/repo", 3), False),
    ]
    assert not seen


def test_fake_engine_set_local_favourite_emits_pending_snapshot_first(
    snapshot_builder: Callable[..., HubSnapshot], tmp_path: Path
) -> None:
    pending = snapshot_builder(rows=[make_row(key=("owner/repo", 3))])
    engine = FakeEngine([pending], settings_path=tmp_path / "hub.json")
    seen: list[HubSnapshot] = []
    engine.on_snapshot = seen.append
    future = engine.set_local_favourite(("owner/repo", 3), True)
    assert seen == [pending]
    assert engine.snapshot is pending
    assert future.result() is None


def test_fake_engine_set_extra_labels_writes_store(fake_engine: FakeEngine) -> None:
    seen: list[HubSnapshot] = []
    fake_engine.on_snapshot = seen.append
    future = fake_engine.set_extra_labels(["bug", "BUG", "hub"])
    assert future.done()
    assert future.result() is None
    assert fake_engine.settings.get("view.extra_labels") == ["bug", "hub"]
    fake_engine.set_extra_labels([])
    assert fake_engine.settings.get("view.extra_labels") == []
    assert fake_engine.extra_labels_set == [["bug", "BUG", "hub"], []]
    assert not seen


def test_fake_engine_set_extra_labels_emits_pending_snapshot_first(
    snapshot_builder: Callable[..., HubSnapshot], tmp_path: Path
) -> None:
    pending = snapshot_builder(rows=[make_row(key=("owner/repo", 3))])
    engine = FakeEngine([pending], settings_path=tmp_path / "hub.json")
    seen: list[HubSnapshot] = []
    engine.on_snapshot = seen.append
    future = engine.set_extra_labels(["bug"])
    assert seen == [pending]
    assert engine.snapshot is pending
    assert future.result() is None


def _build_phases() -> BuildPhases:
    build = BuildInfo(
        job_path="A/Executor",
        folder="A",
        job_name="Executor",
        number=7,
        status="SUCCESS",
        timestamp=NOW,
        duration_ms=60_000,
        url="https://jenkins/job/A/Executor/7/",
    )
    return BuildPhases(build, NOW, (), "console", timedelta(0), (), None)


def test_fake_engine_load_build_phases_resolves_scripted_result(
    fake_engine: FakeEngine,
) -> None:
    value = _build_phases()
    fake_engine.build_phases_result = value
    future = fake_engine.load_build_phases("A/Executor", 7)
    assert future.result(timeout=0) is value
    assert fake_engine.build_phases_calls == [("A/Executor", 7)]


def test_fake_engine_load_build_phases_raises_scripted_exception(
    fake_engine: FakeEngine,
) -> None:
    fake_engine.build_phases_result = RuntimeError("boom")
    future = fake_engine.load_build_phases("A/Executor", 8)
    with pytest.raises(RuntimeError, match="boom"):
        future.result(timeout=0)
    assert fake_engine.build_phases_calls == [("A/Executor", 8)]


def test_fake_engine_load_build_phases_pending_without_result(
    fake_engine: FakeEngine,
) -> None:
    future = fake_engine.load_build_phases("A/Executor", 9)
    assert not future.done()
    assert fake_engine.build_phases_calls == [("A/Executor", 9)]
