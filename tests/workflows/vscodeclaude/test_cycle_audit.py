"""run_launch_cycle: audit only on change, restarted folders unstamped, capacity.

``apply_assessments`` and ``occupied_count`` run for real here, over an
in-memory session store and a temporary audit file.
"""

import copy
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.workflows.vscodeclaude import cleanup as cleanup_module
from mcp_coder.workflows.vscodeclaude.assessment_layers import assess_session
from mcp_coder.workflows.vscodeclaude.cycle import run_launch_cycle
from mcp_coder.workflows.vscodeclaude.session_restart import RestartResult
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchOutcome,
    SessionAction,
    SessionAssessment,
    VSCodeClaudeSession,
)
from tests.workflows.vscodeclaude.conftest import (
    make_assessment,
    make_issue_facts,
    make_session_at,
    make_signals,
)

_CYCLE = "mcp_coder.workflows.vscodeclaude.cycle"
_CLEANUP = "mcp_coder.workflows.vscodeclaude.cleanup"
_ASSESSMENT = "mcp_coder.workflows.vscodeclaude.assessment"
_LAUNCH = "mcp_coder.workflows.vscodeclaude.eligible_launch"
_AUDIT_PATH = "mcp_coder.workflows.vscodeclaude.audit.get_audit_file_path"
_REPO = "owner/repo1"


def _assess(
    folder: str, *, active: bool, within_grace: bool = False
) -> SessionAssessment:
    return assess_session(
        folder=folder,
        signals=make_signals(
            folder_exists=True, title_match=active, within_grace=within_grace
        ),
        issue_facts=make_issue_facts(),
        git_status="Clean",
        directory_empty=False,
        prior_last_active=None,
    )


def _session(folder: str, issue_number: int, *, active: bool) -> VSCodeClaudeSession:
    """A session whose stored last_active already matches its assessment."""
    session = make_session_at(folder, issue_number)
    session["repo"] = _REPO
    session["last_active"] = active
    session["last_active_rule"] = "title" if active else "no_match"
    return session


@pytest.fixture
def audit_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "vscodeclaude_audit.json"
    monkeypatch.setattr(_AUDIT_PATH, lambda: path)
    return path


@pytest.fixture
def cycle(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Patch the cycle's IO; the store lives in ``cycle.store``."""
    state = SimpleNamespace(
        store={"sessions": [], "last_updated": ""},
        assessments={},
        cleanup_stale_sessions=MagicMock(return_value={"deleted": [], "skipped": []}),
        restart_closed_sessions=MagicMock(return_value=[]),
        process_eligible_issues=MagicMock(return_value=[]),
    )
    monkeypatch.setattr(f"{_CYCLE}.load_sessions", lambda: copy.deepcopy(state.store))
    monkeypatch.setattr(f"{_ASSESSMENT}.load_sessions", lambda: state.store)
    monkeypatch.setattr(f"{_ASSESSMENT}.save_sessions", MagicMock())
    monkeypatch.setattr(
        f"{_CYCLE}.build_assessments",
        lambda *_args, **_kwargs: state.assessments,
    )
    monkeypatch.setattr(
        f"{_CYCLE}.load_repo_config",
        lambda name: {"repo_url": f"https://github.com/owner/{name}"},
    )
    for name in (
        "cleanup_stale_sessions",
        "restart_closed_sessions",
        "process_eligible_issues",
    ):
        monkeypatch.setattr(f"{_CYCLE}.{name}", getattr(state, name))
    return state


def _run(
    outcomes: list[LaunchOutcome] | None = None,
    max_sessions: int = 5,
    *,
    workspace_base: str = "/tmp",
) -> Any:
    return run_launch_cycle(
        ["repo1"],
        {"workspace_base": workspace_base, "max_sessions": max_sessions},
        cached_issues_by_repo={_REPO: {9: MagicMock()}},
        enabled_repos=["repo1"],
        log_level=logging.DEBUG,
        outcomes=[] if outcomes is None else outcomes,
    )


def _runs(audit_file: Path) -> list[dict[str, Any]]:
    if not audit_file.exists():
        return []
    runs: list[dict[str, Any]] = json.loads(audit_file.read_text(encoding="utf-8"))[
        "runs"
    ]
    return runs


class TestAuditOnChange:
    """A run block is appended only when the run acted or a stamp changed."""

    def test_run_without_action_or_stamp_appends_nothing(
        self, cycle: SimpleNamespace, audit_file: Path
    ) -> None:
        cycle.store["sessions"] = [_session("C:/w/a", 1, active=True)]
        cycle.assessments = {"C:/w/a": _assess("C:/w/a", active=True)}

        _run()

        assert _runs(audit_file) == []

    def test_run_that_deletes_appends_one(
        self, cycle: SimpleNamespace, audit_file: Path
    ) -> None:
        cycle.store["sessions"] = [_session("C:/w/a", 1, active=True)]
        cycle.assessments = {"C:/w/a": _assess("C:/w/a", active=True)}
        cycle.cleanup_stale_sessions.return_value = {
            "deleted": ["C:/w/gone"],
            "skipped": [],
        }

        _run()

        assert len(_runs(audit_file)) == 1

    def test_run_that_stamps_appends_one(
        self, cycle: SimpleNamespace, audit_file: Path
    ) -> None:
        cycle.store["sessions"] = [_session("C:/w/a", 1, active=False)]
        cycle.assessments = {"C:/w/a": _assess("C:/w/a", active=False)}

        _run()

        assert len(_runs(audit_file)) == 1
        assert "inactive_since" in cycle.store["sessions"][0]

    def test_orphan_removal_writes_an_audit_block(
        self,
        cycle: SimpleNamespace,
        audit_file: Path,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        """Removing an orphan record counts as acting."""
        folder = str(tmp_path / "gone")
        cycle.store["sessions"] = [_session(folder, 1, active=False)]
        cycle.assessments = {
            folder: make_assessment(folder, action=SessionAction.REMOVE_MISSING)
        }

        def remove_session(path: str) -> bool:
            cycle.store["sessions"] = [
                s for s in cycle.store["sessions"] if s["folder"] != path
            ]
            return True

        monkeypatch.setattr(f"{_CLEANUP}.load_sessions", lambda: cycle.store)
        monkeypatch.setattr(f"{_CLEANUP}.remove_session", remove_session)
        monkeypatch.setattr(
            f"{_CYCLE}.cleanup_stale_sessions", cleanup_module.cleanup_stale_sessions
        )

        # The real cleanup scans and deletes inside the workspace base.
        _run(workspace_base=str(tmp_path))

        assert cycle.store["sessions"] == []
        assert len(_runs(audit_file)) == 1


class TestRestartedNotStamped:
    """A session restarted in the cycle is left out of the stamping."""

    def test_restart_appends_audit_and_leaves_no_stamp(
        self, cycle: SimpleNamespace, audit_file: Path
    ) -> None:
        session = _session("C:/w/a", 1, active=False)
        cycle.store["sessions"] = [session]
        # Assessed inactive outside grace before the restart.
        cycle.assessments = {"C:/w/a": _assess("C:/w/a", active=False)}

        def restart(**kwargs: Any) -> None:
            kwargs["results"].append(
                RestartResult("C:/w/a", session=copy.deepcopy(session))
            )

        cycle.restart_closed_sessions.side_effect = restart

        _run()

        assert "inactive_since" not in cycle.store["sessions"][0]
        assert len(_runs(audit_file)) == 1


@pytest.fixture
def launch_io(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Run the real process_eligible_issues with its IO patched; return the launcher."""
    started = make_session_at("C:/w/new", 9)
    launcher = MagicMock(return_value=started)
    patches: dict[str, Any] = {
        "get_github_username": lambda: "me",
        "IssueManager": MagicMock(),
        "_filter_eligible_vscodeclaude_issues": lambda issues, _user: issues,
        "get_issue_status": lambda _issue: "status-07:code-review",
        "is_status_eligible_for_session": lambda _status: True,
        "get_session_for_issue": lambda *_a, **_k: None,
        "load_repo_vscodeclaude_config": lambda _name: {},
        "BranchLookupCache": MagicMock(),
        "IssueBranchManager": MagicMock(),
        "lookup_branch": lambda *_a: "branch",
        "status_requires_linked_branch": lambda _status: False,
        "prepare_and_launch_session": launcher,
    }
    for name, value in patches.items():
        monkeypatch.setattr(f"{_LAUNCH}.{name}", value)
    from mcp_coder.workflows.vscodeclaude.eligible_launch import (
        process_eligible_issues,
    )

    monkeypatch.setattr(f"{_CYCLE}.process_eligible_issues", process_eligible_issues)
    return launcher


class TestCapacityCountsGrace:
    """A session within launch grace holds its slot on the timer path."""

    def _setup(self, cycle: SimpleNamespace, *, within_grace: bool) -> None:
        cycle.store["sessions"] = [
            _session("C:/w/a", 1, active=True),
            _session("C:/w/b", 2, active=False),
        ]
        cycle.assessments = {
            "C:/w/a": _assess("C:/w/a", active=True),
            "C:/w/b": _assess("C:/w/b", active=False, within_grace=within_grace),
        }

    def test_within_grace_at_capacity_does_not_launch(
        self, cycle: SimpleNamespace, audit_file: Path, launch_io: MagicMock
    ) -> None:
        self._setup(cycle, within_grace=True)
        outcomes: list[LaunchOutcome] = []

        result = _run(outcomes, max_sessions=2)

        launch_io.assert_not_called()
        assert result.started == []
        assert [(o.kind, o.reason) for o in outcomes] == [
            ("skipped", "at capacity (2/2)")
        ]

    def test_outside_grace_launches(
        self, cycle: SimpleNamespace, audit_file: Path, launch_io: MagicMock
    ) -> None:
        self._setup(cycle, within_grace=False)
        outcomes: list[LaunchOutcome] = []

        result = _run(outcomes, max_sessions=2)

        launch_io.assert_called_once()
        assert [s["issue_number"] for s in result.started] == [9]
        assert [o.kind for o in outcomes] == ["started"]
