"""Tests for hub.core.engine: registry errors, repo errors, issue_cache globals."""

from __future__ import annotations

from typing import Any

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import (
    AssessContext,
    CellKey,
    ConfigProblem,
    Fact,
    RepoName,
    RowFacts,
)
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import RefreshOutcome, SourceResult
from mcp_coder.hub.core.sources.issue_cache import (
    LAUNCH_PREVIEW,
    ME,
    SOURCE_NAME,
    LaunchPreview,
)
from tests.hub.builders import (
    NOW,
    FnContributor,
    issue_facts,
    make_config_problem,
    make_repo_ref,
)
from tests.hub.fakes import EngineFactory, FakeSource, wait_for

ISSUE_ERROR: CellKey[str | None] = CellKey("issue_error")
REPO = RepoName("repo")


def _issue_error(facts: RowFacts, _ctx: AssessContext, draft: RowDraft) -> None:
    draft.set_cell(ISSUE_ERROR, facts.issue.error)


class Registry:
    """Registry provider whose answer the test changes."""

    def __init__(
        self, registry: RepoRegistry, error: ConfigProblem | None = None
    ) -> None:
        self.value: tuple[RepoRegistry, ConfigProblem | None] = (registry, error)
        self.calls = 0

    def __call__(self) -> tuple[RepoRegistry, ConfigProblem | None]:
        self.calls += 1
        return self.value


def _engine(
    factory: EngineFactory, source: FakeSource, registry: Registry, **kw: Any
) -> HubEngine:
    engine = factory(sources=[source], registry=registry, **kw)
    engine.start()
    wait_for(lambda: source.polls >= 1)
    _refresh(engine)
    return engine


def _refresh(engine: HubEngine) -> None:
    assert engine.refresh(SOURCE_NAME).result(5) is RefreshOutcome.DONE


def test_config_error_is_published_and_engine_keeps_running(
    engine_factory: EngineFactory,
) -> None:
    source = FakeSource(SOURCE_NAME, result=SourceResult(issues=issue_facts(1)))
    problem = make_config_problem()
    registry = Registry(RepoRegistry(), problem)
    engine = _engine(engine_factory, source, registry)
    assert engine.snapshot.config_error == problem
    assert not engine.snapshot.rows
    assert engine.snapshot.sources[SOURCE_NAME].last_error is None

    registry.value = (RepoRegistry(refs=(make_repo_ref(REPO),)), None)
    engine.tick()
    _refresh(engine)
    assert engine.snapshot.config_error is None
    assert [row.key for row in engine.snapshot.rows] == [("owner/repo", 1)]


def test_repo_with_registry_error_has_no_rows_and_is_not_polled(
    engine_factory: EngineFactory,
) -> None:
    broken = RepoName("broken")
    source = FakeSource(
        SOURCE_NAME,
        result=SourceResult(
            issues={**issue_facts(1), **issue_facts(2, repo="owner/broken")}
        ),
    )
    registry = Registry(
        RepoRegistry(refs=(make_repo_ref(REPO),), errors={broken: "repo_url missing"})
    )
    engine = _engine(engine_factory, source, registry)
    snapshot = engine.snapshot
    assert snapshot.repos[broken].error == "repo_url missing"
    assert snapshot.repos[REPO].error is None
    assert [row.key for row in snapshot.rows] == [("owner/repo", 1)]
    assert all(ctx.repos.by_name(broken) is None for ctx in source.contexts)
    assert all(
        [ref.name for ref in ctx.repos.refs] == [REPO] for ctx in source.contexts
    )


def test_repo_error_keeps_rows_with_issue_error(
    engine_factory: EngineFactory,
) -> None:
    source = FakeSource(
        SOURCE_NAME,
        result=SourceResult(issues=issue_facts(1, 2), repo_fetched={REPO: NOW}),
    )
    registry = Registry(RepoRegistry(refs=(make_repo_ref(REPO),)))
    engine = _engine(
        engine_factory,
        source,
        registry,
        contributors=[FnContributor("issue-error", 500, _issue_error)],
    )
    assert engine.snapshot.repos[REPO].error is None

    source.result = SourceResult(repo_errors={REPO: "issue cache build failed"})
    _refresh(engine)
    snapshot = engine.snapshot
    assert snapshot.repos[REPO].error == "issue cache build failed"
    assert snapshot.repos[REPO].last_fetched == NOW
    assert {row.key: row.cells.get(ISSUE_ERROR) for row in snapshot.rows} == {
        ("owner/repo", 1): "issue cache build failed",
        ("owner/repo", 2): "issue cache build failed",
    }
    assert set(snapshot.issues) == {("owner/repo", 1), ("owner/repo", 2)}


def test_launch_preview_kept_when_a_later_run_omits_it(
    engine_factory: EngineFactory,
) -> None:
    preview = LaunchPreview(needs_branch=frozenset({("owner/repo", 1)}))
    source = FakeSource(
        SOURCE_NAME,
        result=SourceResult(
            global_facts={LAUNCH_PREVIEW: Fact(preview, NOW), ME: Fact("me", NOW)}
        ),
    )
    registry = Registry(RepoRegistry(refs=(make_repo_ref(REPO),)))
    engine = _engine(engine_factory, source, registry)
    assert engine.snapshot.global_facts[LAUNCH_PREVIEW].value == preview

    source.result = SourceResult(global_facts={ME: Fact("other", NOW)})
    _refresh(engine)
    global_facts = engine.snapshot.global_facts
    assert global_facts[LAUNCH_PREVIEW].value == preview
    assert global_facts[ME].value == "other"


def test_registry_read_on_every_tick(engine_factory: EngineFactory) -> None:
    source = FakeSource(SOURCE_NAME)
    registry = Registry(RepoRegistry(refs=(make_repo_ref(REPO),)))
    engine = _engine(engine_factory, source, registry)
    before = registry.calls
    engine.tick()
    engine.tick()
    assert registry.calls == before + 2
