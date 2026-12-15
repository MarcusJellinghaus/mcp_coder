"""Tests for the conflict scan and conflict prompt in ``workflow_steps/rebase/conflicts.py``."""

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.workflow_steps.rebase.conflicts import (
    _build_conflict_prompt,
    _has_conflict_markers,
    _show_stage,
)
from tests.workflow_steps.rebase.conftest import (
    _BASE_VERSION,
    _start_conflicted_rebase,
)

_ABSENT_NOTE = "(absent — file does not exist on this side)"


class TestHasConflictMarkers:
    """Plain unit tests for the conflict-marker scan (no git needed)."""

    def test_true_with_real_markers(self, tmp_path: Path) -> None:
        """Genuine ``<<<<<<< `` / ``>>>>>>> `` marker lines are detected."""
        (tmp_path / "conflicted.txt").write_text(
            "<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> abc123 (feature)\n",
            encoding="utf-8",
        )

        assert _has_conflict_markers(tmp_path, "conflicted.txt") is True

    def test_false_for_markdown_underline(self, tmp_path: Path) -> None:
        """A bare ``=======`` line (markdown underline) is not a marker."""
        (tmp_path / "doc.md").write_text(
            "Heading\n=======\n\nLegitimate text.\n", encoding="utf-8"
        )

        assert _has_conflict_markers(tmp_path, "doc.md") is False

    def test_false_for_missing_file(self, tmp_path: Path) -> None:
        """A missing file (legitimately deleted) is marker-free."""
        assert _has_conflict_markers(tmp_path, "gone.txt") is False


@pytest.mark.git_integration
class TestShowStage:
    """Tests for reading an index stage of a conflicted file."""

    def test_missing_side_returns_none(
        self, git_repo_with_files: tuple[Any, Path]
    ) -> None:
        """A delete/modify conflict has no stage 3 (theirs deleted the file)."""
        repo, project_dir = git_repo_with_files

        _start_conflicted_rebase(
            repo, project_dir, "conflict.txt", feature_version=None
        )

        assert _show_stage(project_dir, 3, "conflict.txt") is None
        assert _show_stage(project_dir, 2, "conflict.txt") == _BASE_VERSION.decode()


class TestBuildConflictPrompt:
    """Conflict prompt: three-stage content inlined per file."""

    def test_includes_path_and_all_three_versions(self, tmp_path: Path) -> None:
        """File path and ancestor/ours/theirs contents all appear."""
        with patch(
            "mcp_coder.workflow_steps.rebase.conflicts._show_stage",
            side_effect=lambda _dir, stage, file: f"content-{stage}-{file}",
        ):
            prompt = _build_conflict_prompt(tmp_path, ["src/a.py"])
        assert "src/a.py" in prompt
        for stage in (1, 2, 3):
            assert f"content-{stage}-src/a.py" in prompt
        assert "[conflict_context]" not in prompt

    def test_absent_side_renders_absence_note(self, tmp_path: Path) -> None:
        """A missing side (delete/modify) renders the absence note."""
        with patch(
            "mcp_coder.workflow_steps.rebase.conflicts._show_stage",
            side_effect=lambda _dir, stage, file: (
                None if stage == 3 else f"content-{stage}"
            ),
        ):
            prompt = _build_conflict_prompt(tmp_path, ["src/gone.py"])
        assert _ABSENT_NOTE in prompt
        assert "content-1" in prompt
        assert "content-2" in prompt
        assert "content-3" not in prompt

    def test_multiple_files_each_get_a_block(self, tmp_path: Path) -> None:
        """Every conflicted file appears in the built prompt."""
        with patch(
            "mcp_coder.workflow_steps.rebase.conflicts._show_stage",
            side_effect=lambda _dir, stage, file: f"{file}@{stage}",
        ):
            prompt = _build_conflict_prompt(tmp_path, ["src/a.py", "src/b.py"])
        assert "src/a.py" in prompt
        assert "src/b.py" in prompt
