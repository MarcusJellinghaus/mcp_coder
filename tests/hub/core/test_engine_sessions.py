"""Tests for hub.core.engine with the real ``sessions`` source."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import Fact, HubSnapshot, RepoName, RowView
from mcp_coder.hub.core.publish import STATUS_ROWS
from mcp_coder.hub.core.results import RefreshOutcome, SourceResult
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.sources import sessions as sessions_module
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from mcp_coder.hub.core.sources.sessions import SessionsSource
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAssessment,
    VSCodeClaudeSession,
)
from tests.hub.conftest import (
    DEFAULT_REPO,
    NOW,
    PART_CELL,
    EngineFactory,
    FakeSource,
    SnapshotRecorder,
    make_issue,
    part_cell,
)
from tests.hub.session_fixtures import make_assessment, make_session

K1 = (DEFAULT_REPO, 1)
K2 = (DEFAULT_REPO, 2)
LABEL = "status-07:code-review"
RESET = NOW + timedelta(minutes=10)
CREATE = "-> Create and start"
"""The CLI's ``StatusRow.action`` of a launch row."""
RETRYING = "retrying — see tooltip"


@dataclass
class G2:
    """Scripted G2 calls of the ``sessions`` source."""

    sessions: list[VSCodeClaudeSession] | Exception = field(
        default_factory=lambda: [make_session(1)]
    )
    assess_error: Exception | None = None

    def load_sessions(self) -> dict[str, Any]:
        if isinstance(self.sessions, Exception):
            raise self.sessions
        return {"sessions": list(self.sessions), "last_updated": ""}

    def build_assessments(
        self, sessions: list[VSCodeClaudeSession], *_args: Any, **_kwargs: Any
    ) -> dict[str, SessionAssessment]:
        if self.assess_error is not None:
            raise self.assess_error
        return {s["folder"]: make_assessment(s["folder"]) for s in sessions}


@pytest.fixture(name="g2")
def fixture_g2(monkeypatch: pytest.MonkeyPatch) -> G2:
    """Patch the G2 calls of the ``sessions`` source module."""
    fake = G2()
    monkeypatch.setattr(sessions_module, "load_sessions_strict", fake.load_sessions)
    monkeypatch.setattr(
        sessions_module,
        "load_vscodeclaude_config",
        lambda: {"workspace_base": "C:/w", "max_sessions": 3},
    )
    monkeypatch.setattr(sessions_module, "build_assessments", fake.build_assessments)
    monkeypatch.setattr(sessions_module, "load_to_be_deleted", lambda _base: set())
    return fake


def _issue_cache() -> FakeSource:
    issues: dict[tuple[str, int], IssueData] = {
        key: make_issue(key[1], labels=[LABEL]) for key in (K1, K2)
    }
    preview = LaunchPreview(eligible=tuple((DEFAULT_REPO, i) for i in issues.values()))
    return FakeSource(
        "issue_cache",
        cost="github",
        result=SourceResult(
            issues={key: Fact(issue, NOW) for key, issue in issues.items()},
            repo_fetched={RepoName("repo"): NOW},
            global_facts={LAUNCH_PREVIEW: Fact(preview, NOW)},
        ),
    )


def _rows(snapshot: HubSnapshot) -> dict[tuple[str, int], RowView]:
    return {row.key: row for row in snapshot.rows}


def _start(
    engine_factory: EngineFactory,
) -> tuple[HubEngine, SnapshotRecorder]:
    recorder = SnapshotRecorder()
    engine = engine_factory(
        sources=[_issue_cache(), SessionsSource()],
        selectors=ROW_SELECTORS,
        contributors=[*CONTRIBUTORS, part_cell("sessions")],
        on_snapshot=recorder,
    )
    engine.start()
    recorder.wait(lambda s: K1 in _rows(s) and K2 in _rows(s))
    assert engine.refresh("sessions").result(5) is RefreshOutcome.DONE
    rows = _rows(engine.snapshot)
    assert rows[K1].next_action == "continue in VS Code"
    assert rows[K2].next_action == "your turn: /implementation_review_supervisor"
    return engine, recorder


def test_unreadable_sessions_file_keeps_the_previous_session_facts(
    engine_factory: EngineFactory, g2: G2
) -> None:
    engine, _ = _start(engine_factory)
    good = _rows(engine.snapshot)[K1].cells.get(PART_CELL)
    assert good is not None and good[1] is None
    g2.sessions = OSError("locked")
    assert engine.refresh("sessions").result(5) is RefreshOutcome.ERROR
    snapshot = engine.snapshot
    assert snapshot.sources["sessions"].last_error == "locked"
    row = _rows(snapshot)[K1]
    assert row.cells.get(PART_CELL) == (good[0], "locked")
    assert row.next_action == RETRYING
    assert "sessions error: locked" in row.why
    status_rows = snapshot.global_facts[STATUS_ROWS].value or ()
    assert [r.action for r in status_rows if r.number == 1] != [CREATE]
    assert all(r.folder is not None for r in status_rows if r.number == 1)
    assert _rows(snapshot)[K2].next_action == RETRYING
    assert "sessions unknown" in _rows(snapshot)[K2].why


def test_rate_limit_from_the_sessions_source_pauses_github_sources(
    engine_factory: EngineFactory, g2: G2
) -> None:
    engine, _ = _start(engine_factory)
    good = _rows(engine.snapshot)[K1].cells.get(PART_CELL)
    assert good is not None
    g2.assess_error = GitHubRateLimitError("limit", reset_at=RESET)
    assert engine.refresh("sessions").result(5) is RefreshOutcome.ERROR
    snapshot = engine.snapshot
    assert snapshot.paused_until == RESET
    assert _rows(snapshot)[K1].cells.get(PART_CELL) == (good[0], "limit")
    assert engine.refresh("issue_cache").result(5) is RefreshOutcome.PAUSED
