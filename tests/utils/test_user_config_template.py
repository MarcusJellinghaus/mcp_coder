"""Tests for the create_default_config config-template writer.

Split out of ``test_user_config.py``, following the existing
``test_user_config_schema`` / ``test_user_config_repo_matching`` convention.
"""

import tomllib
from pathlib import Path

import pytest

from mcp_coder.utils.user_config_template import create_default_config


class TestCreateDefaultConfig:
    """Tests for create_default_config function."""

    def test_create_default_config_creates_directory_and_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that config directory and file are created."""
        # Setup
        config_dir = tmp_path / ".mcp_coder"
        config_file = config_dir / "config.toml"

        # Mock get_config_file_path to return test location
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        result = create_default_config()

        # Verify
        assert result is True
        assert config_dir.exists()
        assert config_file.exists()
        assert config_file.is_file()

    def test_create_default_config_returns_true_on_success(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test successful creation returns True."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"

        # Mock get_config_file_path to return test location
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        result = create_default_config()

        # Verify
        assert result is True

    def test_create_default_config_returns_false_if_exists(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that existing config returns False (no overwrite)."""
        # Setup
        config_dir = tmp_path / ".mcp_coder"
        config_file = config_dir / "config.toml"
        config_dir.mkdir(parents=True)
        config_file.write_text("[existing]\nvalue = 'test'", encoding="utf-8")

        # Mock get_config_file_path to return test location
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        result = create_default_config()

        # Verify
        assert result is False
        # Verify existing content was not overwritten
        content = config_file.read_text(encoding="utf-8")
        assert "[existing]" in content
        assert "value = 'test'" in content

    def test_create_default_config_content_has_all_sections(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that created config has all required sections."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"

        # Mock get_config_file_path to return test location
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        create_default_config()

        # Verify - Load and parse TOML content
        with open(config_file, "rb") as f:
            config = tomllib.load(f)

        # Assert all required sections present
        assert "jenkins" in config
        assert "coordinator" in config
        assert "repos" in config["coordinator"]
        assert "mcp_coder" in config["coordinator"]["repos"]
        assert "mcp_workspace" in config["coordinator"]["repos"]

        # Check new issue interaction keys exist in repo sections
        for repo_name in ("mcp_coder", "mcp_workspace"):
            repo = config["coordinator"]["repos"][repo_name]
            assert "update_issue_labels" in repo
            assert "post_issue_comments" in repo

    def test_create_default_config_content_has_example_repos(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that config includes example repository configurations."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"

        # Mock get_config_file_path to return test location
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        create_default_config()

        # Verify - Load and parse TOML content
        with open(config_file, "rb") as f:
            config = tomllib.load(f)

        # Check mcp_coder repo config
        mcp_coder_repo = config["coordinator"]["repos"]["mcp_coder"]
        assert "repo_url" in mcp_coder_repo
        assert "executor_job_path" in mcp_coder_repo
        assert "github_credentials_id" in mcp_coder_repo
        assert "update_issue_labels" in mcp_coder_repo
        assert "post_issue_comments" in mcp_coder_repo

        # Check mcp_workspace repo config
        filesystem_repo = config["coordinator"]["repos"]["mcp_workspace"]
        assert "repo_url" in filesystem_repo
        assert "executor_job_path" in filesystem_repo
        assert "github_credentials_id" in filesystem_repo
        assert "update_issue_labels" in filesystem_repo
        assert "post_issue_comments" in filesystem_repo

    def test_create_default_config_has_llm_section(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that config template contains commented-out [llm] section."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        create_default_config()

        # Verify
        content = config_file.read_text(encoding="utf-8")
        assert "# [llm]" in content
        assert "# default_provider" in content

    def test_create_default_config_has_trusted_commenters(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that config template has a commented-out trusted_commenters key."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        create_default_config()

        # Verify
        content = config_file.read_text(encoding="utf-8")
        assert "# trusted_commenters" in content
        with open(config_file, "rb") as f:
            config = tomllib.load(f)
        assert "trusted_commenters" not in config["github"]

    def test_create_default_config_has_traffic_log(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that config template has commented-out traffic log keys."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        create_default_config()

        # Verify
        content = config_file.read_text(encoding="utf-8")
        assert "# traffic_log = true" in content
        assert "# traffic_log_dir" in content
        with open(config_file, "rb") as f:
            config = tomllib.load(f)
        assert "traffic_log" not in config["github"]
        assert "traffic_log_dir" not in config["github"]

    def test_create_default_config_has_extra_mcp_config(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Template has a commented-out extra_mcp_config in [vscodeclaude]."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        create_default_config()

        # Verify
        lines = config_file.read_text(encoding="utf-8").splitlines()
        header = lines.index("[vscodeclaude]")
        key_lines = [
            i
            for i, line in enumerate(lines)
            if line.startswith('# extra_mcp_config = "~/.claude.json"')
        ]
        assert len(key_lines) == 1
        assert key_lines[0] > header
        with open(config_file, "rb") as f:
            config = tomllib.load(f)
        assert "extra_mcp_config" not in config["vscodeclaude"]

    def test_create_default_config_has_mcp_section(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that config template contains commented-out [mcp] section."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Execute
        create_default_config()

        # Verify
        content = config_file.read_text(encoding="utf-8")
        assert "# [mcp]" in content
        assert "# default_config_path" in content
        assert "relative to --project-dir" in content
        assert "relative to CWD" not in content
        assert "Leave unset" in content
        # Ensure [mcp] does NOT appear as an uncommented section
        lines = content.splitlines()
        uncommented_mcp = [line for line in lines if line.strip() == "[mcp]"]
        assert len(uncommented_mcp) == 0

    def test_optional_repo_flags_commented_in_first_repo_section(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Optional repo flags sit commented out inside the first repo section.

        Uncommenting them must apply them to [coordinator.repos.mcp_coder],
        so they come before the next repo header.
        """
        config_file = tmp_path / ".mcp_coder" / "config.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        create_default_config()

        lines = config_file.read_text(encoding="utf-8").splitlines()
        first_header = lines.index("[coordinator.repos.mcp_coder]")
        second_header = lines.index("[coordinator.repos.mcp_workspace]")
        for key in (
            "auto_review_plan",
            "auto_review_implementation",
            "auto_merge",
            "issue_conversation",
        ):
            matches = [
                i for i, line in enumerate(lines) if line.startswith(f"# {key} = true")
            ]
            assert len(matches) == 1, key
            assert first_header < matches[0] < second_header, key

    def test_optional_repo_flags_inactive(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The optional repo flags are not active in the parsed template."""
        config_file = tmp_path / ".mcp_coder" / "config.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        create_default_config()

        config = tomllib.loads(config_file.read_text(encoding="utf-8"))
        repo = config["coordinator"]["repos"]["mcp_coder"]
        for key in (
            "auto_review_plan",
            "auto_review_implementation",
            "auto_merge",
            "issue_conversation",
        ):
            assert key not in repo

    def test_create_default_config_handles_permission_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test graceful handling of permission errors."""
        # Setup
        config_file = tmp_path / ".mcp_coder" / "config.toml"

        # Mock get_config_file_path to return test location
        monkeypatch.setattr(
            "mcp_coder.utils.user_config_template.get_config_file_path",
            lambda: config_file,
        )

        # Mock Path.write_text to raise PermissionError
        original_write_text = Path.write_text

        def mock_write_text(self: Path, *args: object, **kwargs: object) -> int:
            if self == config_file:
                raise PermissionError("Permission denied")
            return original_write_text(self, *args, **kwargs)  # type: ignore

        monkeypatch.setattr(Path, "write_text", mock_write_text)

        # Execute & Verify - Should raise OSError
        with pytest.raises(OSError):
            create_default_config()
