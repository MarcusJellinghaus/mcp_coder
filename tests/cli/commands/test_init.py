"""Tests for init command functionality."""

import argparse
import logging
import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.cli.commands.init import (
    DEPLOY_SUBDIRS,
    execute_init,
)
from mcp_coder.cli.main import create_parser


class TestInitCommand:
    """Tests for execute_init command handler."""

    @patch("mcp_coder.cli.commands.init._deploy_skills", return_value=(0, 0))
    @patch("mcp_coder.cli.commands.init._find_claude_source_dir")
    @patch("mcp_coder.cli.commands.init.get_config_file_path")
    @patch("mcp_coder.cli.commands.init.create_default_config")
    def test_init_creates_config_success(
        self,
        mock_create: object,
        mock_path: object,
        mock_find: object,
        mock_deploy: object,
        caplog: pytest.LogCaptureFixture,
        tmp_path: Path,
    ) -> None:
        """Test successful config creation prints instructions."""
        mock_create.return_value = True  # type: ignore[attr-defined]
        mock_path.return_value = "/fake/path/config.toml"  # type: ignore[attr-defined]
        mock_find.return_value = tmp_path / "source"  # type: ignore[attr-defined]
        args = argparse.Namespace(
            command="init", just_skills=False, project_dir=str(tmp_path)
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_init(args)

        assert result == 0
        assert "Created default config at:" in caplog.text
        assert "Please update it" in caplog.text
        assert "Next steps:" in caplog.text
        assert "mcp-coder verify" in caplog.text
        assert "mcp-coder gh-tool define-labels" in caplog.text

    @patch("mcp_coder.cli.commands.init._deploy_skills", return_value=(0, 0))
    @patch("mcp_coder.cli.commands.init._find_claude_source_dir")
    @patch("mcp_coder.cli.commands.init.get_config_file_path")
    @patch("mcp_coder.cli.commands.init.create_default_config")
    def test_init_config_already_exists(
        self,
        mock_create: object,
        mock_path: object,
        mock_find: object,
        mock_deploy: object,
        caplog: pytest.LogCaptureFixture,
        tmp_path: Path,
    ) -> None:
        """Test existing config prints already-exists message."""
        mock_create.return_value = False  # type: ignore[attr-defined]
        mock_path.return_value = "/fake/path/config.toml"  # type: ignore[attr-defined]
        mock_find.return_value = tmp_path / "source"  # type: ignore[attr-defined]
        args = argparse.Namespace(
            command="init", just_skills=False, project_dir=str(tmp_path)
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_init(args)

        assert result == 0
        assert "Config already exists:" in caplog.text

    @patch("mcp_coder.cli.commands.init._deploy_skills", return_value=(0, 0))
    @patch("mcp_coder.cli.commands.init._find_claude_source_dir")
    @patch("mcp_coder.cli.commands.init.get_config_file_path")
    @patch("mcp_coder.cli.commands.init.create_default_config")
    def test_init_write_failure(
        self,
        mock_create: object,
        mock_path: object,
        mock_find: object,
        mock_deploy: object,
        caplog: pytest.LogCaptureFixture,
        tmp_path: Path,
    ) -> None:
        """Test write failure returns exit code 1 with error message."""
        mock_create.side_effect = OSError("Permission denied")  # type: ignore[attr-defined]
        mock_path.return_value = "/fake/path/config.toml"  # type: ignore[attr-defined]
        mock_find.return_value = tmp_path / "source"  # type: ignore[attr-defined]
        args = argparse.Namespace(
            command="init", just_skills=False, project_dir=str(tmp_path)
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_init(args)

        assert result == 1
        assert "Failed to write config to" in caplog.text
        assert "Permission denied" in caplog.text

    def test_init_template_content_valid_toml_with_sections(
        self,
        tmp_path: object,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test that created config is valid TOML with expected sections."""
        from pathlib import Path

        from mcp_coder.utils.user_config_template import (
            create_default_config,
        )

        config_path = Path(str(tmp_path)) / ".mcp_coder" / "config.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_path,
        )

        created = create_default_config()

        assert created is True
        assert config_path.exists()

        with open(config_path, "rb") as f:
            data = tomllib.load(f)

        assert "github" in data
        assert "jenkins" in data
        assert "coordinator" in data


class TestInitParser:
    """Tests for init command parser flags."""

    def test_init_default_args(self) -> None:
        """init with no flags sets just_skills=False, project_dir=None."""
        parser = create_parser()
        args = parser.parse_args(["init"])
        assert args.command == "init"
        assert args.just_skills is False
        assert args.project_dir is None

    def test_init_just_skills_flag(self) -> None:
        """--just-skills sets just_skills=True."""
        parser = create_parser()
        args = parser.parse_args(["init", "--just-skills"])
        assert args.just_skills is True

    def test_init_project_dir_flag(self) -> None:
        """--project-dir sets project_dir to given path."""
        parser = create_parser()
        args = parser.parse_args(["init", "--project-dir", "/tmp/foo"])
        assert args.project_dir == "/tmp/foo"

    def test_init_both_flags(self) -> None:
        """--just-skills --project-dir /tmp/foo sets both."""
        parser = create_parser()
        args = parser.parse_args(["init", "--just-skills", "--project-dir", "/tmp/foo"])
        assert args.just_skills is True
        assert args.project_dir == "/tmp/foo"


class TestExecuteInitWithDeploy:
    """Tests for execute_init() with deploy integration."""

    @staticmethod
    def _make_source(base: Path) -> Path:
        """Create a source dir with sample files in all DEPLOY_SUBDIRS."""
        for name in DEPLOY_SUBDIRS:
            d = base / name
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{name}.md").write_text(f"content of {name}")
        return base

    @patch("mcp_coder.cli.commands.init.get_config_file_path")
    @patch("mcp_coder.cli.commands.init.create_default_config")
    def test_default_creates_config_and_deploys(
        self,
        mock_create: object,
        mock_path: object,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Default init creates config AND deploys skills."""
        mock_create.return_value = True  # type: ignore[attr-defined]
        mock_path.return_value = "/fake/config.toml"  # type: ignore[attr-defined]
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        project.mkdir()
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init._find_claude_source_dir",
            lambda: source,
        )
        args = argparse.Namespace(
            command="init", just_skills=False, project_dir=str(project)
        )

        result = execute_init(args)

        assert result == 0
        # Skills deployed
        assert (project / ".claude" / "skills" / "skills.md").exists()
        # Config creation was called
        mock_create.assert_called_once()  # type: ignore[attr-defined]

    @patch("mcp_coder.cli.commands.init.create_default_config")
    def test_just_skills_skips_config(
        self,
        mock_create: object,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """--just-skills deploys skills but does NOT create config."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "project"
        project.mkdir()
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init._find_claude_source_dir",
            lambda: source,
        )
        args = argparse.Namespace(
            command="init", just_skills=True, project_dir=str(project)
        )

        result = execute_init(args)

        assert result == 0
        # Skills deployed
        assert (project / ".claude" / "skills" / "skills.md").exists()
        # Config NOT created
        mock_create.assert_not_called()  # type: ignore[attr-defined]

    def test_project_dir_flag(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """--project-dir targets the specified directory."""
        source = self._make_source(tmp_path / "source")
        project = tmp_path / "target_project"
        project.mkdir()
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init._find_claude_source_dir",
            lambda: source,
        )
        args = argparse.Namespace(
            command="init", just_skills=True, project_dir=str(project)
        )

        result = execute_init(args)

        assert result == 0
        assert (project / ".claude" / "skills" / "skills.md").exists()

    def test_deploy_failure_exits_1(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Exit 1 when source cannot be found (from _find_claude_source_dir)."""

        def _raise_system_exit() -> Path:
            raise SystemExit(1)

        monkeypatch.setattr(
            "mcp_coder.cli.commands.init._find_claude_source_dir",
            _raise_system_exit,
        )
        args = argparse.Namespace(command="init", just_skills=False, project_dir=None)

        with pytest.raises(SystemExit) as exc_info:
            execute_init(args)

        assert exc_info.value.code == 1

    def test_missing_project_dir_exits_1(self, tmp_path: Path) -> None:
        """--project-dir pointing at a non-existent path exits 1."""
        args = argparse.Namespace(
            command="init",
            just_skills=False,
            project_dir=str(tmp_path / "nonexistent"),
        )

        result = execute_init(args)

        assert result == 1

    @patch("mcp_coder.cli.commands.init._deploy_skills")
    def test_self_deploy_is_skipped(
        self,
        mock_deploy: object,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A project holding the mcp-coder repo marker skips the deploy."""
        project = tmp_path / "project"
        marker = project / "src" / "mcp_coder" / "__init__.py"
        marker.parent.mkdir(parents=True)
        marker.touch()
        # Source dir outside the project: the marker alone triggers the guard
        source = tmp_path / "source"
        source.mkdir()
        monkeypatch.setattr(
            "mcp_coder.cli.commands.init._find_claude_source_dir",
            lambda: source,
        )
        args = argparse.Namespace(
            command="init", just_skills=True, project_dir=str(project)
        )

        with caplog.at_level(logging.INFO, logger="mcp_coder.cli.commands.init"):
            result = execute_init(args)

        assert result == 0
        mock_deploy.assert_not_called()  # type: ignore[attr-defined]
        assert "Skipping deploy: running inside mcp-coder source repo" in caplog.text
