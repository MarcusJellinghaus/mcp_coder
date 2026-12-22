"""Shared fixtures for vscodeclaude tests."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.config.label_config import LabelCatalogue, catalogue_from_config
from mcp_coder.mcp_workspace_github import BodyTrust, BodyTrustResult, BranchLookup
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    INACTIVE_CONFIRM_SECONDS,
    IssueFacts,
    assess_issue_state,
    assess_session,
)
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    DetectionSignals,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    Transition,
    VSCodeClaudeSession,
)

# Mock vscodeclaude config data for tests
MOCK_VSCODECLAUDE_CONFIGS: dict[str, dict[str, Any]] = {
    "status-01:created": {
        "emoji": "📝",
        "display_name": "ISSUE ANALYSIS",
        "stage_short": "new",
        "commands": ["/issue_analyse", "/discuss"],
        "color": "green",
    },
    "status-04:plan-review": {
        "emoji": "📋",
        "display_name": "PLAN REVIEW",
        "stage_short": "plan",
        "commands": ["/plan_review", "/discuss"],
        "color": "blue",
    },
    "status-07:code-review": {
        "emoji": "🔍",
        "display_name": "CODE REVIEW",
        "stage_short": "review",
        "commands": ["/implementation_review_supervisor"],
        "color": "yellow",
    },
    "status-10:pr-created": {
        "emoji": "🎉",
        "display_name": "PR CREATED",
        "stage_short": "pr",
    },
}


@pytest.fixture(autouse=True)
def _trusted_body(monkeypatch: pytest.MonkeyPatch) -> None:
    """Treat every issue body as trusted and keep IssueManager off GitHub.

    Tests that need another trust result patch these names themselves.
    """
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.session_launch.evaluate_body_trust",
        MagicMock(
            return_value=BodyTrustResult(status=BodyTrust.TRUSTED, reason="test")
        ),
    )
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.session_launch.IssueManager", MagicMock()
    )
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.eligible_launch.IssueManager", MagicMock()
    )


@pytest.fixture(autouse=True)
def _no_user_extra_mcp_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the developer's real [vscodeclaude] extra_mcp_config out of tests."""
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.session_setup.get_config_values",
        lambda keys: {(s, k): None for s, k, _ in keys},
    )


def patch_branch_cache(
    monkeypatch: pytest.MonkeyPatch,
    module: str,
    branch: str | None = None,
    side_effect: Any = None,
) -> MagicMock:
    """Patch ``<module>.BranchLookupCache`` and ``IssueBranchManager``.

    Every ``BranchLookupCache.load(...)`` in ``module`` returns the same mock
    cache, whose ``lookup`` finds ``branch`` (``not_found`` when None) or
    raises / yields ``side_effect``.

    Returns:
        The mock cache; ``cache_cls`` attribute holds the patched class mock.
    """
    cache = MagicMock()
    cache.lookup.return_value = (
        BranchLookup("found", branch) if branch else BranchLookup("not_found")
    )
    if side_effect is not None:
        cache.lookup.side_effect = side_effect
    cache_cls = MagicMock()
    cache_cls.load.return_value = cache
    cache.cache_cls = cache_cls
    monkeypatch.setattr(f"{module}.BranchLookupCache", cache_cls)
    monkeypatch.setattr(f"{module}.IssueBranchManager", MagicMock())
    return cache


def mock_catalogue() -> LabelCatalogue:
    """Catalogue whose workflow labels carry ``MOCK_VSCODECLAUDE_CONFIGS``."""
    workflow_labels = [
        {
            "internal_id": name.split(":")[1].replace("-", "_"),
            "name": name,
            "color": "aaaaaa",
            "description": name,
            "category": "human_action",
            "default": name == "status-01:created",
            "vscodeclaude": block,
        }
        for name, block in MOCK_VSCODECLAUDE_CONFIGS.items()
    ]
    return catalogue_from_config({"workflow_labels": workflow_labels})


@pytest.fixture
def mock_vscodeclaude_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Serve ``mock_catalogue()`` to the workspace, startup and status-file writers."""
    catalogue = mock_catalogue()
    for module in ("workspace", "startup_script", "status_file"):
        monkeypatch.setattr(
            f"mcp_coder.workflows.vscodeclaude.{module}.load_label_catalogue",
            lambda: catalogue,
        )


# ---------------------------------------------------------------------------
# Shared builders for the vscodeclaude test modules. Plain helpers, imported
# directly.
# ---------------------------------------------------------------------------


def make_signals(
    *,
    folder_exists: bool = True,
    title_match: bool = False,
    cmdline_match: bool = False,
    pid_alive: bool = False,
    found_pid: int | None = None,
    age_seconds: float = 0.0,
    within_grace: bool = False,
    directory_empty: bool = False,
    window_count: int = 0,
    title_authoritative: bool = False,
    inactive_seconds: float | None = None,
) -> DetectionSignals:
    """Build DetectionSignals with everything off by default."""
    return DetectionSignals(
        folder_exists=folder_exists,
        title_match=title_match,
        cmdline_match=cmdline_match,
        pid_alive=pid_alive,
        found_pid=found_pid,
        age_seconds=age_seconds,
        within_grace=within_grace,
        directory_empty=directory_empty,
        window_count=window_count,
        title_authoritative=title_authoritative,
        inactive_seconds=inactive_seconds,
    )


def make_assessment(
    folder: str,
    *,
    active: bool = False,
    action: SessionAction = SessionAction.RESTART,
) -> SessionAssessment:
    """Build a minimal :class:`SessionAssessment` for assessment consumer tests.

    Consumers read ``verdict.active`` and ``decision.action``; the remaining
    typed sub-results are filled with neutral defaults. An inactive session
    has been inactive long enough to pass the time guard.
    """
    rule = LivenessRule.TITLE if active else LivenessRule.NO_MATCH
    return SessionAssessment(
        folder=folder,
        signals=make_signals(title_match=active),
        verdict=LivenessVerdict(active=active, rule=rule),
        issue_state=IssueState(
            is_open=True,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=True,
        ),
        transition=Transition(
            flipped_to_inactive=False,
            prior_last_active=False,
            inactive_seconds=None if active else INACTIVE_CONFIRM_SECONDS,
        ),
        decision=Decision(action=action, reason="", destructive=False),
    )


def make_sample_assessment(folder: str = "/path/to/folder") -> SessionAssessment:
    """A rich, active sample assessment for serializer and explain output tests."""
    return SessionAssessment(
        folder=folder,
        signals=make_signals(
            title_match=True, pid_alive=True, found_pid=1234, age_seconds=12.5
        ),
        verdict=LivenessVerdict(active=True, rule=LivenessRule.TITLE),
        issue_state=IssueState(
            is_open=True,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=True,
            stale_target=None,
        ),
        transition=Transition(flipped_to_inactive=False, prior_last_active=False),
        decision=Decision(
            action=SessionAction.KEEP_ACTIVE,
            reason="vscode running",
            destructive=False,
        ),
    )


def make_issue_facts(
    *,
    is_closed: bool = False,
    is_stale: bool = False,
    is_blocked: bool = False,
    is_unassigned: bool = False,
    is_ineligible: bool = False,
    stale_target: str | None = None,
    blocked_label: str | None = None,
    dependency_blocked: bool = False,
) -> IssueFacts:
    """Build IssueFacts with everything off (i.e. eligible) by default."""
    return IssueFacts(
        is_closed=is_closed,
        is_stale=is_stale,
        is_blocked=is_blocked,
        is_unassigned=is_unassigned,
        is_ineligible=is_ineligible,
        stale_target=stale_target,
        blocked_label=blocked_label,
        dependency_blocked=dependency_blocked,
    )


def make_active(rule: LivenessRule = LivenessRule.TITLE) -> LivenessVerdict:
    """A live verdict."""
    return LivenessVerdict(active=True, rule=rule)


def make_inactive(rule: LivenessRule = LivenessRule.NO_MATCH) -> LivenessVerdict:
    """An inactive verdict."""
    return LivenessVerdict(active=False, rule=rule)


def make_eligible_state() -> IssueState:
    """An eligible (open, not stale/blocked/unassigned) issue state."""
    return assess_issue_state(make_issue_facts())


def make_stale_state(stale_target: str | None = "status-05:bot-pickup") -> IssueState:
    """A stale issue state (destruction candidate)."""
    return assess_issue_state(
        make_issue_facts(is_stale=True, stale_target=stale_target)
    )


# Inactive for INACTIVE_CONFIRM_SECONDS, so DELETE/RESTART pass the time guard.
NO_FLIP = Transition(
    flipped_to_inactive=False,
    prior_last_active=False,
    inactive_seconds=INACTIVE_CONFIRM_SECONDS,
)


def make_transition(
    prior: bool | None, inactive_seconds: float | None = None
) -> Transition:
    """A transition for an inactive verdict with the given prior baseline."""
    return Transition(
        flipped_to_inactive=prior is True,
        prior_last_active=prior,
        inactive_seconds=inactive_seconds,
    )


def make_session() -> VSCodeClaudeSession:
    """A minimal session for serializer/orchestration tests."""
    return VSCodeClaudeSession(
        folder="C:/work/issue-42",
        repo="owner/repo",
        issue_number=42,
        status="status-07:code-review",
        vscode_pid=None,
        vscode_pid_create_time=None,
        started_at="2026-06-26T00:00:00",
        is_intervention=False,
        last_active=None,
        last_active_rule=None,
    )


def make_session_at(folder: str, issue_number: int = 42) -> VSCodeClaudeSession:
    """A minimal session at a specific folder/issue for orchestration tests."""
    session = make_session()
    session["folder"] = folder
    session["issue_number"] = issue_number
    return session


# ---------------------------------------------------------------------------
# Shared helpers for the status-display test modules.
# `_build_assessment` is a plain helper imported directly; `mock_status_checks`
# is a fixture auto-discovered via conftest collection.
# ---------------------------------------------------------------------------


def _build_assessment(
    session: VSCodeClaudeSession,
    *,
    is_closed: bool = False,
    is_running: bool = False,
    is_dirty: bool = False,
    is_stale: bool = False,
    is_ineligible: bool = False,
    stale_target: str | None = None,
    prior_last_active: bool | None = False,
    inactive_seconds: float | None = INACTIVE_CONFIRM_SECONDS,
) -> SessionAssessment:
    """Build the :class:`SessionAssessment` a status row renders.

    The status table now reads the assessment instead of recomputing liveness /
    staleness / git status, so tests inject one built from the same pure layer
    functions production uses (``assess_session``). Folder existence is detected
    from disk so missing-folder cases need no extra flag. By default an
    inactive session has been inactive long enough to pass the time guard.
    """
    folder_exists = Path(session["folder"]).exists()
    if not folder_exists:
        git_status = "Missing"
    elif is_dirty:
        git_status = "Dirty"
    else:
        git_status = "Clean"
    signals = DetectionSignals(
        folder_exists=folder_exists,
        title_match=is_running,
        cmdline_match=False,
        pid_alive=False,
        found_pid=None,
        age_seconds=0.0,
        within_grace=False,
        directory_empty=not folder_exists,
        window_count=0,
        title_authoritative=False,
        inactive_seconds=inactive_seconds,
    )
    issue_facts = IssueFacts(
        is_closed=is_closed,
        is_stale=is_stale,
        is_blocked=False,
        is_unassigned=False,
        is_ineligible=is_ineligible,
        stale_target=stale_target,
    )
    return assess_session(
        folder=session["folder"],
        signals=signals,
        issue_facts=issue_facts,
        git_status=git_status,
        directory_empty=not folder_exists,
        prior_last_active=prior_last_active,
    )


@pytest.fixture
def mock_status_checks() -> Any:
    """Factory fixture returning a per-session assessment-map builder.

    The status table is now an assessment consumer: each session row renders its
    prebuilt :class:`SessionAssessment` rather than recomputing liveness /
    staleness / dirtiness. This fixture captures the desired state flags and
    returns a builder that, given the session, produces the ``assessments``
    argument for ``display_status_table``.

    Usage:
        def test_something(mock_status_checks):
            make_assessments = mock_status_checks(
                is_closed=False, is_running=False, is_dirty=False, is_stale=True
            )
            # ... pass assessments=make_assessments(session)
    """

    def _mock(
        is_closed: bool = False,
        is_running: bool = False,
        is_dirty: bool = False,
        is_stale: bool = True,
    ) -> Any:
        def _build(session: VSCodeClaudeSession) -> dict[str, SessionAssessment]:
            return {
                session["folder"]: _build_assessment(
                    session,
                    is_closed=is_closed,
                    is_running=is_running,
                    is_dirty=is_dirty,
                    is_stale=is_stale,
                )
            }

        return _build

    return _mock
