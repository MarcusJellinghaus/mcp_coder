"""Unit tests for mcp_coder.utils.repo_config."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.repo_config import (
    RepoSection,
    RepoSectionNotFoundError,
    configured_executor_jobs,
    get_repo_flag,
    has_repo_sections,
    load_repo_config,
    resolve_repo_section,
    resolve_repo_url,
    validate_repo_config,
)

_SECTION = "coordinator.repos.myrepo"
_GET_CONFIG_VALUES = "mcp_coder.utils.repo_config.get_config_values"
_LOAD_CONFIG = "mcp_coder.utils.repo_config.load_config"


class TestLoadRepoConfig:
    """Tests for load_repo_config function."""

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_success(self, mock_get_config: MagicMock) -> None:
        """Test successful loading of repository configuration."""
        mock_get_config.return_value = {
            (
                "coordinator.repos.mcp_coder",
                "repo_url",
            ): "https://github.com/user/repo.git",
            ("coordinator.repos.mcp_coder", "executor_job_path"): "Folder/job-name",
            ("coordinator.repos.mcp_coder", "github_credentials_id"): "github-pat",
            ("coordinator.repos.mcp_coder", "executor_os"): None,
            ("coordinator.repos.mcp_coder", "update_issue_labels"): None,
            ("coordinator.repos.mcp_coder", "post_issue_comments"): None,
            ("coordinator.repos.mcp_coder", "issue_conversation"): None,
        }

        result = load_repo_config("mcp_coder")

        assert result is not None
        assert result["repo_url"] == "https://github.com/user/repo.git"
        assert result["executor_job_path"] == "Folder/job-name"
        assert result["github_credentials_id"] == "github-pat"
        assert result["executor_os"] == "linux"  # Default

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_missing_repo(self, mock_get_config: MagicMock) -> None:
        """Test that missing repository returns dict with None values."""
        mock_get_config.return_value = {
            ("coordinator.repos.nonexistent_repo", "repo_url"): None,
            ("coordinator.repos.nonexistent_repo", "executor_job_path"): None,
            ("coordinator.repos.nonexistent_repo", "github_credentials_id"): None,
            ("coordinator.repos.nonexistent_repo", "executor_os"): None,
            ("coordinator.repos.nonexistent_repo", "update_issue_labels"): None,
            ("coordinator.repos.nonexistent_repo", "post_issue_comments"): None,
            ("coordinator.repos.nonexistent_repo", "issue_conversation"): None,
        }

        result = load_repo_config("nonexistent_repo")

        assert result is not None
        assert result["repo_url"] is None
        assert result["executor_job_path"] is None
        assert result["github_credentials_id"] is None
        assert result["executor_os"] == "linux"  # Default

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_defaults_executor_os(
        self, mock_get_config: MagicMock
    ) -> None:
        """Test executor_os defaults to 'linux' when not specified."""
        mock_get_config.return_value = {
            (
                "coordinator.repos.test_repo",
                "repo_url",
            ): "https://github.com/test/repo.git",
            ("coordinator.repos.test_repo", "executor_job_path"): "Tests/test",
            ("coordinator.repos.test_repo", "github_credentials_id"): "cred-id",
            ("coordinator.repos.test_repo", "executor_os"): None,  # Not in config
            ("coordinator.repos.test_repo", "update_issue_labels"): None,
            ("coordinator.repos.test_repo", "post_issue_comments"): None,
            ("coordinator.repos.test_repo", "issue_conversation"): None,
        }

        config = load_repo_config("test_repo")

        assert config["executor_os"] == "linux"

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_normalizes_executor_os(
        self, mock_get_config: MagicMock
    ) -> None:
        """Test executor_os is normalized to lowercase."""
        mock_get_config.return_value = {
            (
                "coordinator.repos.test_repo",
                "repo_url",
            ): "https://github.com/test/repo.git",
            ("coordinator.repos.test_repo", "executor_job_path"): "Tests/test",
            ("coordinator.repos.test_repo", "github_credentials_id"): "cred-id",
            ("coordinator.repos.test_repo", "executor_os"): "Windows",  # Mixed case
            ("coordinator.repos.test_repo", "update_issue_labels"): None,
            ("coordinator.repos.test_repo", "post_issue_comments"): None,
            ("coordinator.repos.test_repo", "issue_conversation"): None,
        }

        config = load_repo_config("test_repo")

        assert config["executor_os"] == "windows"  # Normalized to lowercase

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_includes_issue_interaction_flags(
        self, mock_get_config: MagicMock
    ) -> None:
        """Test config includes update_issue_labels and post_issue_comments when set to True."""
        section = "coordinator.repos.test_repo"
        mock_get_config.return_value = {
            (section, "repo_url"): "https://github.com/test/repo.git",
            (section, "executor_job_path"): "Tests/test",
            (section, "github_credentials_id"): "cred-id",
            (section, "executor_os"): "linux",
            (section, "update_issue_labels"): True,
            (section, "post_issue_comments"): True,
            (section, "issue_conversation"): None,
        }

        config = load_repo_config("test_repo")

        assert config["update_issue_labels"] is True
        assert config["post_issue_comments"] is True

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_defaults_flags_to_true_when_missing(
        self, mock_get_config: MagicMock
    ) -> None:
        """Test flags default to True when not present in config."""
        section = "coordinator.repos.test_repo"
        mock_get_config.return_value = {
            (section, "repo_url"): "https://github.com/test/repo.git",
            (section, "executor_job_path"): "Tests/test",
            (section, "github_credentials_id"): "cred-id",
            (section, "executor_os"): None,
            (section, "update_issue_labels"): None,
            (section, "post_issue_comments"): None,
            (section, "issue_conversation"): None,
        }

        config = load_repo_config("test_repo")

        assert config["update_issue_labels"] is True
        assert config["post_issue_comments"] is True

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_respects_explicit_false(
        self, mock_get_config: MagicMock
    ) -> None:
        """Test an explicit false in config disables the flags."""
        section = "coordinator.repos.test_repo"
        mock_get_config.return_value = {
            (section, "repo_url"): "https://github.com/test/repo.git",
            (section, "executor_job_path"): "Tests/test",
            (section, "github_credentials_id"): "cred-id",
            (section, "executor_os"): None,
            (section, "update_issue_labels"): False,
            (section, "post_issue_comments"): False,
            (section, "issue_conversation"): None,
        }

        config = load_repo_config("test_repo")

        assert config["update_issue_labels"] is False
        assert config["post_issue_comments"] is False

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_issue_conversation_true_when_set(
        self, mock_get_config: MagicMock
    ) -> None:
        """issue_conversation is True when the section sets it to true."""
        section = "coordinator.repos.test_repo"
        mock_get_config.return_value = {
            (section, "repo_url"): "https://github.com/test/repo.git",
            (section, "executor_job_path"): "Tests/test",
            (section, "github_credentials_id"): "cred-id",
            (section, "executor_os"): None,
            (section, "update_issue_labels"): None,
            (section, "post_issue_comments"): None,
            (section, "issue_conversation"): True,
        }

        config = load_repo_config("test_repo")

        assert config["issue_conversation"] is True

    @patch(_GET_CONFIG_VALUES)
    def test_load_repo_config_issue_conversation_false_when_missing(
        self, mock_get_config: MagicMock
    ) -> None:
        """issue_conversation defaults to False when the section omits it."""
        section = "coordinator.repos.test_repo"
        mock_get_config.return_value = {
            (section, "repo_url"): "https://github.com/test/repo.git",
            (section, "executor_job_path"): "Tests/test",
            (section, "github_credentials_id"): "cred-id",
            (section, "executor_os"): None,
            (section, "update_issue_labels"): None,
            (section, "post_issue_comments"): None,
            (section, "issue_conversation"): None,
        }

        config = load_repo_config("test_repo")

        assert config["issue_conversation"] is False


class TestValidateRepoConfig:
    """Tests for validate_repo_config function."""

    def test_validate_repo_config_missing_repo_url(self) -> None:
        """Test validation fails when repo_url is missing."""
        config: dict[str, str | bool | int | list[str] | None] = {
            "repo_url": None,
            "executor_job_path": "Folder/job-name",
            "github_credentials_id": "github-pat",
        }

        with pytest.raises(
            ValueError, match="Config file:.*value for field 'repo_url' missing"
        ):
            validate_repo_config("mcp_coder", config)

    def test_validate_repo_config_missing_executor_job_path(self) -> None:
        """Test validation fails when executor_job_path is missing."""
        config: dict[str, str | bool | int | list[str] | None] = {
            "repo_url": "https://github.com/user/repo.git",
            "executor_job_path": None,
            "github_credentials_id": "github-pat",
        }

        with pytest.raises(
            ValueError,
            match="Config file:.*value for field 'executor_job_path' missing",
        ):
            validate_repo_config("mcp_coder", config)

    def test_validate_repo_config_missing_github_credentials_id(self) -> None:
        """Test validation fails when github_credentials_id is missing."""
        config: dict[str, str | bool | int | list[str] | None] = {
            "repo_url": "https://github.com/user/repo.git",
            "executor_job_path": "Folder/job-name",
            "github_credentials_id": None,
        }

        with pytest.raises(
            ValueError,
            match="Config file:.*value for field 'github_credentials_id' missing",
        ):
            validate_repo_config("mcp_coder", config)

    def test_validate_repo_config_invalid_executor_os(self) -> None:
        """Test validation fails for invalid executor_os values."""
        config: dict[str, str | bool | int | list[str] | None] = {
            "repo_url": "https://github.com/test/repo.git",
            "executor_job_path": "Tests/test",
            "github_credentials_id": "cred-id",
            "executor_os": "macos",  # Invalid value (already normalized to lowercase)
        }

        with pytest.raises(
            ValueError,
            match=r"executor_os.*invalid.*got.*macos.*windows.*linux.*case-insensitive",
        ):
            validate_repo_config("test_repo", config)

    def test_validate_repo_config_valid_executor_os(self) -> None:
        """Test validation passes for valid executor_os values (case-insensitive)."""
        for os_value in ["windows", "linux"]:
            config: dict[str, str | bool | int | list[str] | None] = {
                "repo_url": "https://github.com/test/repo.git",
                "executor_job_path": "Tests/test",
                "github_credentials_id": "cred-id",
                "executor_os": os_value,  # Already normalized to lowercase by load_repo_config
            }

            validate_repo_config("test_repo", config)

    def test_validate_repo_config_returns_the_four_fields(self) -> None:
        """The returned dict holds the required fields and executor_os only."""
        config: dict[str, str | bool | int | list[str] | None] = {
            "repo_url": "https://github.com/test/repo.git",
            "executor_job_path": "Tests/test",
            "github_credentials_id": "cred-id",
            "executor_os": "windows",
            "update_issue_labels": True,
            "post_issue_comments": False,
            "issue_conversation": True,
        }

        assert validate_repo_config("test_repo", config) == {
            "repo_url": "https://github.com/test/repo.git",
            "executor_job_path": "Tests/test",
            "github_credentials_id": "cred-id",
            "executor_os": "windows",
        }

    def test_validate_repo_config_returns_default_executor_os(self) -> None:
        """A config without executor_os yields linux."""
        config: dict[str, str | bool | int | list[str] | None] = {
            "repo_url": "https://github.com/test/repo.git",
            "executor_job_path": "Tests/test",
            "github_credentials_id": "cred-id",
        }

        assert validate_repo_config("test_repo", config)["executor_os"] == "linux"


def _with_repos(repos: Any) -> dict[str, Any]:
    return {"coordinator": {"repos": repos}}


class TestConfiguredExecutorJobs:
    """Tests for configured_executor_jobs."""

    def test_duplicates_collapse(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Repos sharing one job path yield it once."""
        config = _with_repos(
            {
                "a": {"executor_job_path": "W/Executor"},
                "b": {"executor_job_path": "W/Executor"},
            }
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert configured_executor_jobs() == ["W/Executor"]

    def test_sorted(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Distinct job paths come back sorted."""
        config = _with_repos(
            {
                "a": {"executor_job_path": "W/Executor"},
                "b": {"executor_job_path": "T/Other"},
            }
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert configured_executor_jobs() == ["T/Other", "W/Executor"]

    def test_blanks_and_non_dict_sections_skipped(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Blank, missing and non-string paths and non-table sections are ignored."""
        config = _with_repos(
            {
                "blank": {"executor_job_path": "   "},
                "empty": {"executor_job_path": ""},
                "missing": {"repo_url": "https://github.com/o/r"},
                "number": {"executor_job_path": 5},
                "scalar": "not a table",
                "ok": {"executor_job_path": "W/Executor"},
            }
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert configured_executor_jobs() == ["W/Executor"]

    def test_no_coordinator_table(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A config without [coordinator] has no executor jobs."""
        monkeypatch.setattr(_LOAD_CONFIG, dict)
        assert not configured_executor_jobs()

    def test_repos_not_a_table(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A non-table coordinator.repos value has no executor jobs."""
        monkeypatch.setattr(_LOAD_CONFIG, lambda: _with_repos("oops"))
        assert not configured_executor_jobs()


class TestHasRepoSections:
    """Tests for has_repo_sections."""

    def test_no_coordinator_table(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A config without [coordinator] has no repo sections."""
        monkeypatch.setattr(_LOAD_CONFIG, dict)
        assert has_repo_sections() is False

    def test_empty_repos_table(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An empty coordinator.repos table has no repo sections."""
        monkeypatch.setattr(_LOAD_CONFIG, lambda: _with_repos({}))
        assert has_repo_sections() is False

    def test_entry_without_repo_url_counts(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Any entry counts, also one without a repo_url."""
        config = _with_repos({"a": {"executor_job_path": "W/E"}})
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert has_repo_sections() is True

    def test_repos_not_a_table(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A non-table coordinator.repos value has no repo sections."""
        monkeypatch.setattr(_LOAD_CONFIG, lambda: _with_repos("oops"))
        assert has_repo_sections() is False


class TestResolveRepoUrl:
    """Tests for resolve_repo_url."""

    def test_section_name_hit(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A section name returns that section's repo_url as written."""
        config = _with_repos(
            {
                "other": {"repo_url": "https://github.com/o/other.git"},
                "mcp_coder": {"repo_url": "https://github.com/owner/repo.git"},
            }
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert resolve_repo_url("mcp_coder") == "https://github.com/owner/repo.git"

    def test_section_name_case_must_match(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Section names match exactly, case included."""
        config = _with_repos(
            {"mcp_coder": {"repo_url": "https://github.com/owner/repo.git"}}
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        with pytest.raises(ValueError, match="No coordinator section matches"):
            resolve_repo_url("MCP_Coder")

    def test_owner_repo_hit_case_insensitive(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """owner/repo matches the parsed repo_url regardless of case."""
        config = _with_repos({"a": {"repo_url": "https://github.com/owner/repo.git"}})
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert resolve_repo_url("Owner/Repo") == "https://github.com/owner/repo.git"

    def test_owner_repo_hit_ssh_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """owner/repo matches an SSH repo_url."""
        config = _with_repos({"a": {"repo_url": "git@github.com:owner/repo.git"}})
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert resolve_repo_url("owner/repo") == "git@github.com:owner/repo.git"

    def test_unknown_value_lists_sections(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No match raises ValueError naming every configured section."""
        config = _with_repos(
            {
                "alpha": {"repo_url": "https://github.com/o/alpha.git"},
                "beta": {"repo_url": "https://github.com/o/beta.git"},
            }
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        with pytest.raises(ValueError) as exc_info:
            resolve_repo_url("x")
        message = str(exc_info.value)
        assert message.startswith("No coordinator section matches --repo 'x'")
        assert "configured sections: alpha, beta" in message

    def test_unknown_owner_repo_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An owner/repo matching no section raises ValueError."""
        config = _with_repos({"a": {"repo_url": "https://github.com/o/alpha.git"}})
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        with pytest.raises(
            ValueError, match="No coordinator section matches --repo 'o/beta'"
        ):
            resolve_repo_url("o/beta")

    def test_sections_without_usable_url_skipped(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing, blank, non-string and unparseable repo_urls are skipped."""
        config = _with_repos(
            {
                "missing": {"executor_job_path": "W/Executor"},
                "blank": {"repo_url": ""},
                "number": {"repo_url": 5},
                "scalar": "not a table",
                "bad": {"repo_url": "not a url"},
                "good": {"repo_url": "https://github.com/owner/repo.git"},
            }
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert resolve_repo_url("owner/repo") == "https://github.com/owner/repo.git"
        assert resolve_repo_url("good") == "https://github.com/owner/repo.git"
        with pytest.raises(ValueError):
            resolve_repo_url("missing")

    def test_no_coordinator_table(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A config without [coordinator] reports no configured sections."""
        monkeypatch.setattr(_LOAD_CONFIG, dict)
        with pytest.raises(ValueError, match="configured sections: none"):
            resolve_repo_url("mcp_coder")

    def test_repos_not_a_table(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A non-table coordinator.repos value reports no configured sections."""
        monkeypatch.setattr(_LOAD_CONFIG, lambda: _with_repos("oops"))
        with pytest.raises(ValueError, match="configured sections: none"):
            resolve_repo_url("mcp_coder")


class TestResolveRepoSection:
    """Tests for resolve_repo_section."""

    def test_section_name_returns_name_url_and_job(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A section name returns the section's name, repo_url and job."""
        config = _with_repos(
            {
                "other": {"repo_url": "https://github.com/o/other.git"},
                "mcp_coder": {
                    "repo_url": "https://github.com/owner/repo.git",
                    "executor_job_path": "W/Executor",
                },
            }
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert resolve_repo_section("mcp_coder") == RepoSection(
            name="mcp_coder",
            repo_url="https://github.com/owner/repo.git",
            executor_job_path="W/Executor",
        )

    def test_owner_repo_case_insensitive_returns_section_name(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """owner/repo matches regardless of case and yields the section name."""
        config = _with_repos(
            {
                "mcp_coder": {
                    "repo_url": "https://github.com/owner/repo.git",
                    "executor_job_path": "W/Executor",
                }
            }
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        section = resolve_repo_section("Owner/Repo")
        assert section.name == "mcp_coder"
        assert section.repo_url == "https://github.com/owner/repo.git"
        assert section.executor_job_path == "W/Executor"

    def test_owner_repo_matches_ssh_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """owner/repo matches an SSH repo_url."""
        config = _with_repos({"a": {"repo_url": "git@github.com:owner/repo.git"}})
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        section = resolve_repo_section("owner/repo")
        assert section.name == "a"
        assert section.repo_url == "git@github.com:owner/repo.git"

    @pytest.mark.parametrize(
        "section_body",
        [
            {},
            {"executor_job_path": ""},
            {"executor_job_path": "   "},
            {"executor_job_path": 5},
        ],
        ids=["missing", "empty", "blank", "non_string"],
    )
    def test_unusable_job_path_is_none(
        self, monkeypatch: pytest.MonkeyPatch, section_body: dict[str, Any]
    ) -> None:
        """A missing, blank or non-string executor_job_path becomes None."""
        config = _with_repos(
            {"a": {"repo_url": "https://github.com/owner/repo.git", **section_body}}
        )
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        assert resolve_repo_section("a").executor_job_path is None
        assert resolve_repo_section("owner/repo").executor_job_path is None

    def test_unparseable_url_matches_by_name(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A non-empty but unparseable repo_url still matches by section name."""
        config = _with_repos({"bad": {"repo_url": "not a url"}})
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        section = resolve_repo_section("bad")
        assert section == RepoSection(
            name="bad", repo_url="not a url", executor_job_path=None
        )

    def test_unknown_value_raises_not_found(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No match raises RepoSectionNotFoundError, a ValueError subclass."""
        config = _with_repos({"alpha": {"repo_url": "https://github.com/o/alpha.git"}})
        monkeypatch.setattr(_LOAD_CONFIG, lambda: config)
        with pytest.raises(RepoSectionNotFoundError) as exc_info:
            resolve_repo_section("o/beta")
        assert isinstance(exc_info.value, ValueError)
        message = str(exc_info.value)
        assert message.startswith("No coordinator section matches --repo 'o/beta'")
        assert "configured sections: alpha" in message

    def test_config_load_error_is_plain_value_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A load_config() error propagates unchanged, not as not-found."""

        def _raise() -> dict[str, Any]:
            raise ValueError("bad toml")

        monkeypatch.setattr(_LOAD_CONFIG, _raise)
        with pytest.raises(ValueError, match="bad toml") as exc_info:
            resolve_repo_section("mcp_coder")
        assert not isinstance(exc_info.value, RepoSectionNotFoundError)


class TestGetRepoFlag:
    """Test cases for get_repo_flag."""

    @patch("mcp_coder.utils.repo_config.get_config_values")
    @patch(
        "mcp_coder.utils.repo_config.find_repo_section_by_url",
        return_value=_SECTION,
    )
    @patch(
        "mcp_coder.utils.repo_config.get_repository_identifier",
        return_value=MagicMock(https_url="https://github.com/org/repo"),
    )
    def test_flag_true_returns_true(
        self,
        _mock_id: MagicMock,
        _mock_find: MagicMock,
        mock_config: MagicMock,
    ) -> None:
        """Flag set True in the matching section -> True."""
        mock_config.return_value = {(_SECTION, "auto_review_plan"): True}
        result = get_repo_flag(Path("/tmp/project"), "auto_review_plan")
        assert result is True

    @patch("mcp_coder.utils.repo_config.get_config_values")
    @patch(
        "mcp_coder.utils.repo_config.find_repo_section_by_url",
        return_value=_SECTION,
    )
    @patch(
        "mcp_coder.utils.repo_config.get_repository_identifier",
        return_value=MagicMock(https_url="https://github.com/org/repo"),
    )
    def test_flag_false_returns_false(
        self,
        _mock_id: MagicMock,
        _mock_find: MagicMock,
        mock_config: MagicMock,
    ) -> None:
        """Flag set False in the matching section -> False."""
        mock_config.return_value = {(_SECTION, "auto_review_plan"): False}
        result = get_repo_flag(Path("/tmp/project"), "auto_review_plan")
        assert result is False

    @patch("mcp_coder.utils.repo_config.get_config_values")
    @patch(
        "mcp_coder.utils.repo_config.find_repo_section_by_url",
        return_value=_SECTION,
    )
    @patch(
        "mcp_coder.utils.repo_config.get_repository_identifier",
        return_value=MagicMock(https_url="https://github.com/org/repo"),
    )
    def test_flag_unset_returns_default_false(
        self,
        _mock_id: MagicMock,
        _mock_find: MagicMock,
        mock_config: MagicMock,
    ) -> None:
        """Flag unset (None) -> default False."""
        mock_config.return_value = {(_SECTION, "auto_review_plan"): None}
        result = get_repo_flag(Path("/tmp/project"), "auto_review_plan")
        assert result is False

    @patch("mcp_coder.utils.repo_config.get_config_values")
    @patch(
        "mcp_coder.utils.repo_config.find_repo_section_by_url",
        return_value=_SECTION,
    )
    @patch(
        "mcp_coder.utils.repo_config.get_repository_identifier",
        return_value=MagicMock(https_url="https://github.com/org/repo"),
    )
    def test_flag_unset_returns_default_true(
        self,
        _mock_id: MagicMock,
        _mock_find: MagicMock,
        mock_config: MagicMock,
    ) -> None:
        """Flag unset (None) with default True -> True."""
        mock_config.return_value = {(_SECTION, "auto_review_plan"): None}
        result = get_repo_flag(Path("/tmp/project"), "auto_review_plan", default=True)
        assert result is True

    @patch("mcp_coder.utils.repo_config.find_repo_section_by_url", return_value=None)
    @patch(
        "mcp_coder.utils.repo_config.get_repository_identifier",
        return_value=MagicMock(https_url="https://github.com/org/unknown-repo"),
    )
    def test_no_matching_section_returns_default(
        self,
        _mock_id: MagicMock,
        _mock_find: MagicMock,
    ) -> None:
        """No matching config section -> default."""
        assert get_repo_flag(Path("/tmp/project"), "auto_review_plan") is False
        assert (
            get_repo_flag(Path("/tmp/project"), "auto_review_plan", default=True)
            is True
        )

    @patch(
        "mcp_coder.utils.repo_config.get_repository_identifier",
        return_value=None,
    )
    def test_no_git_remote_returns_default(self, _mock_id: MagicMock) -> None:
        """No git remote (identifier is None) -> default."""
        assert get_repo_flag(Path("/tmp/project"), "auto_review_plan") is False
        assert (
            get_repo_flag(Path("/tmp/project"), "auto_review_plan", default=True)
            is True
        )

    @patch("mcp_coder.utils.repo_config.get_config_values")
    @patch(
        "mcp_coder.utils.repo_config.find_repo_section_by_url",
        return_value=_SECTION,
    )
    @patch(
        "mcp_coder.utils.repo_config.get_repository_identifier",
        return_value=MagicMock(https_url="https://github.com/org/repo"),
    )
    def test_non_boolean_value_returns_default(
        self,
        _mock_id: MagicMock,
        _mock_find: MagicMock,
        mock_config: MagicMock,
    ) -> None:
        """Non-boolean value -> default (defensive isinstance guard)."""
        mock_config.return_value = {(_SECTION, "auto_review_plan"): "true"}
        result = get_repo_flag(Path("/tmp/project"), "auto_review_plan")
        assert result is False
