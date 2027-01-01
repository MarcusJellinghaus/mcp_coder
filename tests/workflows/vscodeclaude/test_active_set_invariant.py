"""Invariant tests: the assessment is built once per launch cycle at entry.

Verifies the observe/apply split of ``run_launch_cycle``:
- it builds the per-session assessment exactly once at entry via
  ``build_assessments`` (one ``DetectionSnapshot`` per run), regardless of how
  many downstream consumers (cleanup, restart) read the result;
- it applies the assessment exactly once (``apply_assessments`` — the single
  mutation point).
"""

from pathlib import Path
from unittest.mock import Mock

import pytest

from mcp_coder.workflows.vscodeclaude.cycle import run_launch_cycle
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAction,
    VSCodeClaudeSession,
)
from tests.workflows.vscodeclaude.conftest import make_assessment


def _build_sessions(tmp_path: Path, count: int) -> list[VSCodeClaudeSession]:
    """Build N mock sessions with on-disk folders so artifacts checks pass."""
    sessions: list[VSCodeClaudeSession] = []
    for i in range(count):
        folder = tmp_path / f"session_{i}"
        folder.mkdir()
        sessions.append(
            {
                "folder": str(folder),
                "repo": "owner/repo",
                "issue_number": 100 + i,
                "status": "status-07:code-review",
                "vscode_pid": 1000 + i,
                "vscode_pid_create_time": None,
                "last_active": None,
                "last_active_rule": None,
                "started_at": "2024-01-01T00:00:00Z",
                "is_intervention": False,
            }
        )
    return sessions


def _patch_common(
    monkeypatch: pytest.MonkeyPatch,
    sessions: list[VSCodeClaudeSession],
    tmp_path: Path,
) -> tuple[Mock, Mock]:
    """Patch shared dependencies; return (build_assessments, apply_assessments) mocks."""
    # Isolate sessions.json writes
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
        lambda: tmp_path / "sessions.json",
    )

    # One assessment per session at command entry (the read-only build).
    build_mock = Mock(
        side_effect=lambda sess, cached=None, **_kwargs: {
            s["folder"]: make_assessment(s["folder"], action=SessionAction.SKIP)
            for s in sess
        }
    )
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.cycle.build_assessments",
        build_mock,
    )

    # The single mutation point — patched so we can assert call counts without
    # touching disk.
    apply_mock = Mock()
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.cycle.apply_assessments",
        apply_mock,
    )

    # Stub out load_sessions to return our fixture sessions
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.cycle.load_sessions",
        lambda: {"sessions": sessions, "last_updated": ""},
    )
    # Avoid cache builds that hit GitHub
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.cycle.build_cached_issues_by_repo",
        lambda repo_names, sessions=None: ({}, set()),
    )

    return build_mock, apply_mock


class TestBuildOnceInvariant:
    """build_assessments runs exactly once per cycle (one snapshot per cycle)."""

    def test_launch_builds_once_and_applies_once(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Launch builds the assessment once and applies it once (mutation point)."""
        sessions = _build_sessions(tmp_path, count=3)
        build_mock, apply_mock = _patch_common(monkeypatch, sessions, tmp_path)

        # Stub launch-only collaborators
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cycle.cleanup_stale_sessions",
            Mock(return_value={"deleted": [], "skipped": []}),
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cycle.restart_closed_sessions",
            Mock(return_value=[]),
        )

        # An empty cache skips the launch phase.
        run_launch_cycle(
            ["myrepo"],
            {"workspace_base": str(tmp_path), "max_sessions": 5},
            max_sessions=5,
            cleanup=False,
            repo_filter=None,
            skip_github_install=True,
            cached_issues_by_repo={},
        )

        assert build_mock.call_count == 1
        apply_mock.assert_called_once()
