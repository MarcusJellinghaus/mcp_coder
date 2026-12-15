"""Tests for the project-instructions rows in the verify PROMPTS section.

A separate module from ``test_verify.py``, which is already at 727 lines —
six more tests there would cross the repo's 750-line file-size guidance
(``mcp-coder check file-size --max-lines 750``).

The ``find_context_claude_md`` probe runs the real walk, bounded at
``tmp_path`` so a CLAUDE.md in a real ancestor (the home directory included)
cannot reach the assertions.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.utils import find_context_claude_md
from mcp_coder.utils.verify_render import STATUS_SYMBOLS

from .conftest import fake_probes, run_verify


def _prompts_section(output: str) -> list[str]:
    """Return the PROMPTS section lines, section header excluded."""
    lines = output.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("=== PROMPTS "))
    section: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("=== "):
            break
        section.append(line)
    return section


def _bounded_walk(stop_at: Path) -> MagicMock:
    """A ``find_context_claude_md`` probe: the real walk, ending at *stop_at*."""
    return MagicMock(
        side_effect=lambda start: find_context_claude_md(start, stop_at=stop_at)
    )


def _run_verify(
    project_dir: Path,
    capsys: pytest.CaptureFixture[str],
    find_context: MagicMock,
) -> list[str]:
    """Run verify against *project_dir* and return its PROMPTS lines."""
    probes = fake_probes(find_context_claude_md=find_context)
    run_verify(probes, project_dir=str(project_dir))
    return _prompts_section(capsys.readouterr().out)


def _row(section: list[str], label: str) -> str:
    """Return the single row whose label field is *label*."""
    matches = [line for line in section if line.strip().startswith(label)]
    assert len(matches) == 1, f"expected exactly one {label!r} row, got {matches!r}"
    return matches[0]


class TestVerifyReportsClaudeCwd:
    """The Claude working directory is named before the run, not after."""

    def test_claude_cwd_row_names_project_dir(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        section = _run_verify(tmp_path, capsys, _bounded_walk(tmp_path))

        row = _row(section, "Claude cwd")
        assert str(tmp_path.resolve()) in row
        assert STATUS_SYMBOLS["success"] in row


class TestVerifyReportsProjectInstructions:
    """Every CLAUDE.md found at any ancestor level is named."""

    def test_project_claude_md_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "CLAUDE.md").write_text("rules", encoding="utf-8")

        section = _run_verify(tmp_path, capsys, _bounded_walk(tmp_path))

        row = _row(section, "Project instructions")
        assert str((tmp_path / "CLAUDE.md").resolve()) in row
        assert STATUS_SYMBOLS["success"] in row

    def test_both_candidates_at_the_same_level_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "CLAUDE.md").write_text("rules", encoding="utf-8")
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "CLAUDE.md").write_text("more", encoding="utf-8")

        section = _run_verify(tmp_path, capsys, _bounded_walk(tmp_path))

        rendered = "\n".join(section)
        assert str((tmp_path / "CLAUDE.md").resolve()) in rendered
        assert str((tmp_path / ".claude" / "CLAUDE.md").resolve()) in rendered
        # Continuation rows carry an empty label, so only the first is labelled.
        labelled = [
            line for line in section if line.strip().startswith("Project instructions")
        ]
        assert len(labelled) == 1

    def test_none_found_uses_success_marker(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # The walk itself is covered by the find_context_claude_md tests; what
        # this test owns is the rendering of the empty result.
        section = _run_verify(tmp_path, capsys, MagicMock(return_value=[]))

        row = _row(section, "Project instructions")
        assert "none found" in row
        # A project may legitimately have no CLAUDE.md - not a warning.
        assert STATUS_SYMBOLS["success"] in row
        assert STATUS_SYMBOLS["warning"] not in row

    def test_hit_outside_project_dir_warns(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "CLAUDE.md").write_text("stale rules", encoding="utf-8")
        project_dir = tmp_path / "repo"
        project_dir.mkdir()

        section = _run_verify(project_dir, capsys, _bounded_walk(tmp_path))

        row = _row(section, "Project instructions")
        assert str((tmp_path / "CLAUDE.md").resolve()) in row
        assert STATUS_SYMBOLS["warning"] in row
        assert "outside project directory" in row

    def test_own_claude_md_does_not_mask_a_stale_ancestor(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Claude loads the whole chain, so verify reports the whole chain.

        Verify annotates each row with whether that file lies inside the
        project - informational, per row. The run-time report is the one that
        warns, and only when *no* file lies inside project_dir, so a healthy
        project like this one draws no warning there.
        """
        stale = tmp_path / "CLAUDE.md"
        stale.write_text("call mcp__filesystem__*", encoding="utf-8")
        project_dir = tmp_path / "repo"
        project_dir.mkdir()
        own = project_dir / "CLAUDE.md"
        own.write_text("project rules", encoding="utf-8")

        section = _run_verify(project_dir, capsys, _bounded_walk(tmp_path))

        labelled = _row(section, "Project instructions")
        assert str(own.resolve()) in labelled
        assert STATUS_SYMBOLS["warning"] not in labelled

        stale_row = next(line for line in section if str(stale.resolve()) in line)
        assert STATUS_SYMBOLS["warning"] in stale_row
        assert "outside project directory" in stale_row


class TestVerifyRedundancyRowUnmoved:
    """Regression guard on the insertion point of the new rows."""

    def test_redundancy_row_still_last_in_section(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "CLAUDE.md").write_text("rules", encoding="utf-8")
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "CLAUDE.md").write_text("proj", encoding="utf-8")
        (tmp_path / "pyproject.toml").write_text(
            '[tool.mcp-coder.prompts]\nproject-prompt = ".claude/CLAUDE.md"\n',
            encoding="utf-8",
        )

        section = _run_verify(tmp_path, capsys, _bounded_walk(tmp_path))

        def index_of(label: str) -> int:
            return section.index(_row(section, label))

        assert (
            index_of("Claude mode")
            < index_of("Claude cwd")
            < index_of("Project instructions")
            < index_of("Redundancy")
        )
