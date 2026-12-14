"""Tests for init's Claude source lookup and skill deployment."""

import logging
from pathlib import Path

import pytest

from mcp_coder import __version__
from mcp_coder.cli.commands.init import (
    DEPLOY_SUBDIRS,
    _deploy_skills,
    _find_claude_source_dir,
    _has_all_subdirs,
    _is_mcp_coder_repo,
    _source_files,
    _update_skills,
)


class TestFindClaudeSourceDir:
    """Tests for _find_claude_source_dir() resolver."""

    @staticmethod
    def _make_claude_dir(base: Path) -> Path:
        """Create a directory with all required DEPLOY_SUBDIRS."""
        for name in DEPLOY_SUBDIRS:
            (base / name).mkdir(parents=True, exist_ok=True)
        return base

    def test_finds_via_importlib_resources(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns importlib.resources path when resources/claude/skills/ exists."""
        pkg_root = tmp_path / "pkg"
        pkg_root.mkdir()
        claude_dir = pkg_root / "resources" / "claude"
        self._make_claude_dir(claude_dir)

        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.files",
            lambda _name: pkg_root,
        )

        result = _find_claude_source_dir()
        assert result == claude_dir

    def test_falls_back_to_repo_root(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Falls back to repo-root .claude/ when importlib path is empty."""
        # Make importlib path invalid
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.files",
            lambda _name: tmp_path / "nonexistent",
        )

        # Create a fake repo root with .claude/
        repo_root = tmp_path / "repo"
        repo_root.mkdir()
        claude_dir = repo_root / ".claude"
        self._make_claude_dir(claude_dir)

        # Place a fake __file__ inside the repo, plus the repo marker
        # (src/mcp_coder/__init__.py) that _find_claude_source_dir requires.
        fake_file = repo_root / "src" / "mcp_coder" / "cli" / "commands" / "init.py"
        fake_file.parent.mkdir(parents=True)
        fake_file.touch()
        (repo_root / "src" / "mcp_coder" / "__init__.py").touch()

        # We need to monkeypatch __file__ in the module
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.__file__",
            str(fake_file),
        )

        result = _find_claude_source_dir()
        assert result == claude_dir

    def test_rejects_foreign_project_without_marker(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A foreign project's .claude/ is not accepted without mcp-coder marker.

        Simulates the editable-install-into-foreign-project scenario: an
        ancestor directory has .claude/{skills,knowledge_base,agents}/ but
        no src/mcp_coder/__init__.py marker, so it must be rejected.
        """
        # Make importlib path invalid
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.files",
            lambda _name: tmp_path / "nonexistent",
        )

        # Foreign project with .claude/ but no mcp-coder marker
        foreign = tmp_path / "foreign_project"
        foreign.mkdir()
        claude_dir = foreign / ".claude"
        self._make_claude_dir(claude_dir)

        # Place fake __file__ somewhere under foreign (as if editable-installed)
        fake_file = foreign / "subdir" / "init.py"
        fake_file.parent.mkdir(parents=True)
        fake_file.touch()
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.__file__",
            str(fake_file),
        )

        with pytest.raises(SystemExit) as exc_info:
            _find_claude_source_dir()

        assert exc_info.value.code == 1

    def test_exits_when_both_fail(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Calls sys.exit(1) when neither location has the required subdirs."""
        # Make importlib path invalid
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.files",
            lambda _name: tmp_path / "nonexistent",
        )

        # Point __file__ at a location with no .claude/ ancestor
        fake_file = tmp_path / "isolated" / "init.py"
        fake_file.parent.mkdir(parents=True)
        fake_file.touch()
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.__file__",
            str(fake_file),
        )

        with caplog.at_level(logging.ERROR), pytest.raises(SystemExit) as exc_info:
            _find_claude_source_dir()

        assert exc_info.value.code == 1
        assert "skills/" in caplog.text
        assert "knowledge_base/" in caplog.text
        assert "agents/" in caplog.text
        assert "pip install --force-reinstall mcp-coder" in caplog.text

    def test_requires_all_subdirs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Directory missing any of skills/knowledge_base/agents is rejected."""
        # Make importlib path have only 2 of 3 subdirs
        pkg_root = tmp_path / "pkg"
        pkg_root.mkdir()
        claude_dir = pkg_root / "resources" / "claude"
        claude_dir.mkdir(parents=True)
        (claude_dir / "skills").mkdir()
        (claude_dir / "knowledge_base").mkdir()
        # agents/ is missing

        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.files",
            lambda _name: pkg_root,
        )

        # Point __file__ at a location with no .claude/ ancestor
        fake_file = tmp_path / "isolated" / "init.py"
        fake_file.parent.mkdir(parents=True)
        fake_file.touch()
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init.__file__",
            str(fake_file),
        )

        with pytest.raises(SystemExit) as exc_info:
            _find_claude_source_dir()

        assert exc_info.value.code == 1


class TestHasAllSubdirs:
    """Tests for _has_all_subdirs() helper."""

    def test_returns_true_when_all_present(self, tmp_path: Path) -> None:
        for name in DEPLOY_SUBDIRS:
            (tmp_path / name).mkdir()
        assert _has_all_subdirs(tmp_path) is True

    def test_returns_false_when_missing(self, tmp_path: Path) -> None:
        (tmp_path / "skills").mkdir()
        assert _has_all_subdirs(tmp_path) is False

    def test_returns_false_for_nonexistent_dir(self, tmp_path: Path) -> None:
        assert _has_all_subdirs(tmp_path / "nope") is False


class TestDeploySkills:
    """Tests for _deploy_skills() function."""

    @staticmethod
    def _make_source(base: Path) -> Path:
        """Create a source dir with sample files in all DEPLOY_SUBDIRS."""
        for name in DEPLOY_SUBDIRS:
            d = base / name
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{name}.md").write_text(f"content of {name}")
        return base

    def test_deploy_to_empty_project(self, tmp_path: Path) -> None:
        """All files deployed when target .claude/ doesn't exist."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        project.mkdir()

        added, skipped = _deploy_skills(source, project)

        assert added == 3
        assert skipped == 0
        for name in DEPLOY_SUBDIRS:
            assert (project / ".claude" / name / f"{name}.md").exists()

    def test_never_overwrites_existing_files(self, tmp_path: Path) -> None:
        """Existing files are skipped, not overwritten."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        target = project / ".claude" / "skills"
        target.mkdir(parents=True)
        (target / "skills.md").write_text("original content")

        _deploy_skills(source, project)

        assert (target / "skills.md").read_text() == "original content"

    def test_returns_correct_counts(self, tmp_path: Path) -> None:
        """Returns (added, skipped) counts matching actual operations."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        # Pre-create one file to be skipped
        target = project / ".claude" / "skills"
        target.mkdir(parents=True)
        (target / "skills.md").write_text("existing")

        added, skipped = _deploy_skills(source, project)

        assert added == 2
        assert skipped == 1

    def test_skipped_files_emit_warning(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Each skipped file produces a warning log message."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        target = project / ".claude" / "skills"
        target.mkdir(parents=True)
        (target / "skills.md").write_text("existing")

        with caplog.at_level(logging.WARNING):
            _deploy_skills(source, project)

        assert "Skipped (exists):" in caplog.text

    def test_creates_intermediate_directories(self, tmp_path: Path) -> None:
        """Creates nested dirs (e.g., skills/plan_review/) as needed."""
        source = tmp_path / "source"
        nested = source / "skills" / "plan_review"
        nested.mkdir(parents=True)
        (nested / "deep.md").write_text("nested content")
        # Create other required subdirs (empty)
        for name in ("knowledge_base", "agents"):
            (source / name).mkdir(parents=True, exist_ok=True)

        project = tmp_path / "project"
        project.mkdir()

        _deploy_skills(source, project)

        assert (project / ".claude" / "skills" / "plan_review" / "deep.md").exists()
        assert (
            project / ".claude" / "skills" / "plan_review" / "deep.md"
        ).read_text() == "nested content"

    def test_handles_missing_source_subdir(self, tmp_path: Path) -> None:
        """Gracefully handles source dir missing a subdir (e.g., no agents/)."""
        source = tmp_path / "source"
        # Only create skills/ and knowledge_base/, skip agents/
        for name in ("skills", "knowledge_base"):
            d = source / name
            d.mkdir(parents=True)
            (d / f"{name}.md").write_text(f"content of {name}")

        project = tmp_path / "project"
        project.mkdir()

        added, skipped = _deploy_skills(source, project)

        assert added == 2
        assert skipped == 0


class TestMcpCoderOnlyExclusions:
    """mcp-coder-only files are never deployed."""

    @staticmethod
    def _make_source(base: Path) -> Path:
        """Create a source dir with mcp-coder-only files next to generic ones."""
        files_to_write = (
            "agents/epic-run-operator.md",
            "agents/other.md",
            "skills/epic_run/SKILL.md",
            "skills/epic_run/watch_list_mode.md",
            "skills/epic_runner/SKILL.md",
            "knowledge_base/kb.md",
        )
        for rel in files_to_write:
            path = base / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"content of {rel}")
        return base

    def test_excluded_files_not_deployed(self, tmp_path: Path) -> None:
        """epic-run-operator and skills/epic_run/ stay out; neighbours deploy."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        project.mkdir()

        _deploy_skills(source, project)

        target = project / ".claude"
        assert not (target / "agents" / "epic-run-operator.md").exists()
        assert not (target / "skills" / "epic_run").exists()
        assert (target / "agents" / "other.md").exists()
        assert (target / "skills" / "epic_runner" / "SKILL.md").exists()
        assert (target / "knowledge_base" / "kb.md").exists()

    def test_excluded_files_not_counted(self, tmp_path: Path) -> None:
        """Excluded files count as neither added nor skipped."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        existing = project / ".claude" / "agents" / "epic-run-operator.md"
        existing.parent.mkdir(parents=True)
        existing.write_text("old operator")

        added, skipped = _deploy_skills(source, project)

        assert (added, skipped) == (3, 0)
        assert existing.read_text() == "old operator"

    def test_source_files_sorted_and_filtered(self, tmp_path: Path) -> None:
        """_source_files returns sorted relative paths without excluded files."""
        source = self._make_source(tmp_path / "source")
        (source / "knowledge_base" / "python.md").write_text("python")

        result = _source_files(source, skip_python=True)

        assert result == sorted(
            [
                Path("agents/other.md"),
                Path("knowledge_base/kb.md"),
                Path("skills/epic_runner/SKILL.md"),
            ]
        )

    def test_source_files_keeps_python_without_skip(self, tmp_path: Path) -> None:
        """knowledge_base/python.md is listed when skip_python is False."""
        source = self._make_source(tmp_path / "source")
        (source / "knowledge_base" / "python.md").write_text("python")

        result = _source_files(source, skip_python=False)

        assert Path("knowledge_base/python.md") in result


class TestIsMcpCoderRepo:
    """Tests for _is_mcp_coder_repo() marker check."""

    def test_true_with_marker(self, tmp_path: Path) -> None:
        marker = tmp_path / "src" / "mcp_coder" / "__init__.py"
        marker.parent.mkdir(parents=True)
        marker.touch()
        assert _is_mcp_coder_repo(tmp_path) is True

    def test_false_without_marker(self, tmp_path: Path) -> None:
        (tmp_path / "src" / "mcp_coder").mkdir(parents=True)
        assert _is_mcp_coder_repo(tmp_path) is False


class TestUpdateSkills:
    """Tests for _update_skills() refresh of deployed files."""

    @staticmethod
    def _make_source(base: Path) -> Path:
        """Create a source dir with one LF file in each of DEPLOY_SUBDIRS."""
        for name in DEPLOY_SUBDIRS:
            d = base / name
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{name}.md").write_bytes(f"content of {name}\n".encode())
        return base

    @staticmethod
    def _write(path: Path, data: bytes) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_added_file_created(self, tmp_path: Path) -> None:
        """A file missing in the target is created with the source content."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        project.mkdir()

        result = _update_skills(source, project, skip_python=False, dry_run=False)

        assert result == {
            "agents/agents.md": "added",
            "knowledge_base/knowledge_base.md": "added",
            "skills/skills.md": "added",
        }
        dest = project / ".claude" / "skills" / "skills.md"
        assert dest.read_bytes() == b"content of skills\n"

    def test_differing_file_overwritten(self, tmp_path: Path) -> None:
        """A target file with other text gets the source content."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        dest = self._write(project / ".claude" / "skills" / "skills.md", b"old\n")

        result = _update_skills(source, project, skip_python=False, dry_run=False)

        assert result["skills/skills.md"] == "overwritten"
        assert dest.read_bytes() == b"content of skills\n"

    def test_identical_file_unchanged(self, tmp_path: Path) -> None:
        """An identical target file is reported unchanged and left alone."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        dest = self._write(
            project / ".claude" / "skills" / "skills.md", b"content of skills\n"
        )
        mtime = dest.stat().st_mtime_ns

        result = _update_skills(source, project, skip_python=False, dry_run=False)

        assert result["skills/skills.md"] == "unchanged"
        assert dest.read_bytes() == b"content of skills\n"
        assert dest.stat().st_mtime_ns == mtime

    def test_crlf_source_vs_lf_target_unchanged(self, tmp_path: Path) -> None:
        """Same text with different line endings counts as unchanged."""
        source = self._make_source(tmp_path / "source")
        (source / "skills" / "skills.md").write_bytes(b"line one\r\nline two\r\n")
        project = tmp_path / "project"
        dest = self._write(
            project / ".claude" / "skills" / "skills.md", b"line one\nline two\n"
        )

        result = _update_skills(source, project, skip_python=False, dry_run=False)

        assert result["skills/skills.md"] == "unchanged"
        assert dest.read_bytes() == b"line one\nline two\n"

    def test_overwrite_keeps_target_line_ending(self, tmp_path: Path) -> None:
        """An overwritten CRLF target keeps CRLF with the new LF source text."""
        source = self._make_source(tmp_path / "source")
        (source / "skills" / "skills.md").write_bytes(b"new one\nnew two\n")
        project = tmp_path / "project"
        dest = self._write(
            project / ".claude" / "skills" / "skills.md", b"old one\r\nold two\r\n"
        )

        result = _update_skills(source, project, skip_python=False, dry_run=False)

        assert result["skills/skills.md"] == "overwritten"
        assert dest.read_bytes() == b"new one\r\nnew two\r\n"

    def test_extra_target_file_not_in_source(self, tmp_path: Path) -> None:
        """A target file without a source counterpart is reported, never deleted."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        extra = self._write(project / ".claude" / "skills" / "old" / "SKILL.md", b"x")

        result = _update_skills(source, project, skip_python=False, dry_run=False)

        assert result["skills/old/SKILL.md"] == "not in source"
        assert extra.read_bytes() == b"x"

    def test_excluded_file_not_in_source(self, tmp_path: Path) -> None:
        """A target copy of an mcp-coder-only file is reported and left alone."""
        source = self._make_source(tmp_path / "source")
        self._write(source / "skills" / "epic_run" / "SKILL.md", b"new epic run\n")
        project = tmp_path / "project"
        dest = self._write(
            project / ".claude" / "skills" / "epic_run" / "SKILL.md",
            b"old epic run\n",
        )

        result = _update_skills(source, project, skip_python=False, dry_run=False)

        assert result["skills/epic_run/SKILL.md"] == "not in source"
        assert dest.read_bytes() == b"old epic run\n"

    def test_skip_python_ignores_python_md(self, tmp_path: Path) -> None:
        """With skip_python, python.md is neither updated nor reported."""
        source = self._make_source(tmp_path / "source")
        self._write(source / "knowledge_base" / "python.md", b"new python\n")
        project = tmp_path / "project"
        dest = self._write(
            project / ".claude" / "knowledge_base" / "python.md", b"old python\n"
        )

        result = _update_skills(source, project, skip_python=True, dry_run=False)

        assert "knowledge_base/python.md" not in result
        assert dest.read_bytes() == b"old python\n"

    def test_dry_run_writes_nothing(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Dry run reports added / overwritten files without writing them."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        dest = self._write(project / ".claude" / "skills" / "skills.md", b"old\n")

        with caplog.at_level(logging.DEBUG):
            result = _update_skills(source, project, skip_python=False, dry_run=True)

        assert result["skills/skills.md"] == "overwritten"
        assert result["agents/agents.md"] == "added"
        assert dest.read_bytes() == b"old\n"
        assert not (project / ".claude" / "agents").exists()
        assert not (project / ".claude" / "knowledge_base").exists()
        assert "dry run" in caplog.text

    @pytest.mark.parametrize("dry_run", [False, True])
    def test_non_utf8_target_skipped(
        self, dry_run: bool, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A non-UTF-8 target file is reported and kept; the others still run."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        cp1252 = "café – old\n".encode("cp1252")
        bad = self._write(project / ".claude" / "skills" / "skills.md", cp1252)
        other = self._write(project / ".claude" / "agents" / "agents.md", b"old\n")

        with caplog.at_level(logging.DEBUG):
            result = _update_skills(source, project, skip_python=False, dry_run=dry_run)

        assert result == {
            "agents/agents.md": "overwritten",
            "knowledge_base/knowledge_base.md": "added",
            "skills/skills.md": "skipped (not UTF-8)",
        }
        assert bad.read_bytes() == cp1252
        assert "skipped (not UTF-8): skills/skills.md" in caplog.text
        assert "1 skipped (not UTF-8)" in caplog.text
        expected_other = b"old\n" if dry_run else b"content of agents\n"
        assert other.read_bytes() == expected_other
        kb = project / ".claude" / "knowledge_base" / "knowledge_base.md"
        assert kb.exists() is not dry_run

    def test_logs_per_file_and_summary(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """One line per file plus a summary naming source path and version."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        self._write(project / ".claude" / "skills" / "skills.md", b"old\n")
        self._write(project / ".claude" / "skills" / "old" / "SKILL.md", b"x")

        with caplog.at_level(logging.DEBUG):
            _update_skills(source, project, skip_python=False, dry_run=False)

        assert "added: agents/agents.md" in caplog.text
        assert "overwritten: skills/skills.md" in caplog.text
        assert "not in source: skills/old/SKILL.md" in caplog.text
        assert (
            "Skills update: 2 added, 1 overwritten, 0 unchanged, 1 not in source"
            in caplog.text
        )
        assert str(source) in caplog.text
        assert f"mcp-coder {__version__}" in caplog.text
        assert "dry run" not in caplog.text
