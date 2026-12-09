"""Test git operations for VSCode Claude workspace."""

from pathlib import Path
from typing import Any

import pytest

from mcp_coder.utils.subprocess_runner import CalledProcessError
from mcp_coder.workflows.vscodeclaude.workspace_git import (
    create_working_folder,
    get_working_folder_path,
    setup_git_repo,
)

_MODULE = "mcp_coder.workflows.vscodeclaude.workspace_git"
_URL = "https://github.com/owner/repo.git"


class _GitFakes:
    """Records calls to the shim functions patched into workspace_git.py."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.clone_args: list[tuple[str, Path]] = []
        self.checkout_args: list[tuple[str, Path]] = []
        self.is_repo = True
        self.clone_error: Exception | None = None
        self.checkout_ok = True
        self.fetch_ok = True
        self.pull_result: dict[str, Any] = {
            "success": True,
            "error": None,
            "returncode": 0,
            "stderr": "",
        }

    def is_git_repository(self, project_dir: Path) -> bool:
        self.calls.append("is_git_repository")
        return self.is_repo

    def clone_repo(self, url: str, target_path: Path) -> None:
        self.calls.append("clone_repo")
        self.clone_args.append((url, target_path))
        if self.clone_error is not None:
            raise self.clone_error

    def checkout_branch(self, branch: str, repo_path: Path) -> bool:
        self.calls.append("checkout_branch")
        self.checkout_args.append((branch, repo_path))
        return self.checkout_ok

    def fetch_remote(self, repo_path: Path) -> bool:
        self.calls.append("fetch_remote")
        return self.fetch_ok

    def pull(self, project_dir: Path) -> dict[str, Any]:
        self.calls.append("pull")
        return self.pull_result


@pytest.fixture
def git_fakes(monkeypatch: pytest.MonkeyPatch) -> _GitFakes:
    """Patch the shim functions in workspace_git.py with recording fakes."""
    fakes = _GitFakes()
    for name in (
        "is_git_repository",
        "clone_repo",
        "checkout_branch",
        "fetch_remote",
        "pull",
    ):
        monkeypatch.setattr(f"{_MODULE}.{name}", getattr(fakes, name))
    return fakes


class TestGitOperations:
    """Test git clone/checkout/pull operations."""

    def test_setup_git_repo_clone_new(
        self, tmp_path: Path, git_fakes: _GitFakes
    ) -> None:
        """Clones when folder is empty, then checkout/fetch/pull."""
        folder = tmp_path / "new_repo"
        folder.mkdir()

        setup_git_repo(folder, _URL, "main")

        assert git_fakes.clone_args == [(_URL, folder)]
        assert git_fakes.calls == [
            "clone_repo",
            "checkout_branch",
            "fetch_remote",
            "pull",
        ]

    def test_setup_git_repo_existing(
        self, tmp_path: Path, git_fakes: _GitFakes, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Valid .git: no delete, no clone; checkout, fetch and pull."""
        rmtree_called: list[Path] = []
        monkeypatch.setattr(
            f"{_MODULE}.shutil.rmtree",
            lambda path, **kwargs: rmtree_called.append(path),
        )
        folder = tmp_path / "existing_repo"
        folder.mkdir()
        (folder / ".git").mkdir()

        setup_git_repo(folder, _URL, "feature-branch")

        assert not rmtree_called
        assert "clone_repo" not in git_fakes.calls
        assert git_fakes.checkout_args == [("feature-branch", folder)]
        assert git_fakes.calls[-2:] == ["fetch_remote", "pull"]

    def test_setup_git_repo_uses_main_default(
        self, tmp_path: Path, git_fakes: _GitFakes
    ) -> None:
        """Uses main branch when branch_name is None."""
        folder = tmp_path / "repo"
        folder.mkdir()
        (folder / ".git").mkdir()

        setup_git_repo(folder, _URL, None)

        assert git_fakes.checkout_args == [("main", folder)]

    def test_setup_git_repo_folder_with_content_no_git(
        self, tmp_path: Path, git_fakes: _GitFakes
    ) -> None:
        """Raises error when folder has content but no .git."""
        folder = tmp_path / "has_content"
        folder.mkdir()
        (folder / "somefile.txt").write_text("content")

        with pytest.raises(ValueError, match="not a git repository"):
            setup_git_repo(folder, _URL, "main")

        assert "clone_repo" not in git_fakes.calls

    def test_setup_git_repo_corrupted_git_reclones(
        self, tmp_path: Path, git_fakes: _GitFakes
    ) -> None:
        """Deletes folder contents and reclones when .git is not a valid repo."""
        git_fakes.is_repo = False
        folder = tmp_path / "corrupted_repo"
        folder.mkdir()
        (folder / ".git").mkdir()
        (folder / "stale.txt").write_text("stale")

        setup_git_repo(folder, _URL, "main")

        assert folder.exists()
        assert not any(folder.iterdir())
        assert git_fakes.clone_args == [(_URL, folder)]
        assert git_fakes.calls == [
            "is_git_repository",
            "clone_repo",
            "checkout_branch",
            "fetch_remote",
            "pull",
        ]

    def test_setup_git_repo_clone_failure(
        self, tmp_path: Path, git_fakes: _GitFakes
    ) -> None:
        """A clone ValueError becomes CalledProcessError without chaining."""
        git_fakes.clone_error = ValueError("Failed to clone 'https://x': boom")
        folder = tmp_path / "new_repo"
        folder.mkdir()

        with pytest.raises(CalledProcessError) as exc_info:
            setup_git_repo(folder, _URL, "main")

        assert exc_info.value.cmd == "clone_repo"
        assert exc_info.value.returncode == 1
        assert exc_info.value.output == "Failed to clone 'https://x': boom"
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__suppress_context__ is True
        assert "checkout_branch" not in git_fakes.calls

    def test_setup_git_repo_checkout_failure(
        self, tmp_path: Path, git_fakes: _GitFakes
    ) -> None:
        """Failed checkout raises CalledProcessError(cmd='checkout_branch')."""
        git_fakes.checkout_ok = False
        folder = tmp_path / "repo"
        folder.mkdir()
        (folder / ".git").mkdir()

        with pytest.raises(CalledProcessError) as exc_info:
            setup_git_repo(folder, _URL, "feature")

        assert exc_info.value.cmd == "checkout_branch"
        assert exc_info.value.output == "Failed to checkout branch 'feature'"
        assert "fetch_remote" not in git_fakes.calls

    def test_setup_git_repo_fetch_failure(
        self, tmp_path: Path, git_fakes: _GitFakes
    ) -> None:
        """Failed fetch raises CalledProcessError(cmd='fetch_remote')."""
        git_fakes.fetch_ok = False
        folder = tmp_path / "repo"
        folder.mkdir()
        (folder / ".git").mkdir()

        with pytest.raises(CalledProcessError) as exc_info:
            setup_git_repo(folder, _URL, "main")

        assert exc_info.value.cmd == "fetch_remote"
        assert "pull" not in git_fakes.calls

    def test_setup_git_repo_pull_failure(
        self, tmp_path: Path, git_fakes: _GitFakes
    ) -> None:
        """Failed pull raises CalledProcessError(cmd='pull') with error/stderr."""
        git_fakes.pull_result = {
            "success": False,
            "error": "git pull failed (exit 1)",
            "returncode": 1,
            "stderr": "fatal: conflict",
        }
        folder = tmp_path / "repo"
        folder.mkdir()
        (folder / ".git").mkdir()

        with pytest.raises(CalledProcessError) as exc_info:
            setup_git_repo(folder, _URL, "main")

        assert exc_info.value.cmd == "pull"
        assert exc_info.value.output == "git pull failed (exit 1)"
        assert exc_info.value.stderr == "fatal: conflict"


class TestWorkingFolder:
    """Test working folder path and creation."""

    def test_get_working_folder_path(self) -> None:
        """Constructs correct folder path."""
        path = get_working_folder_path(
            workspace_base="/home/user/projects",
            repo_name="mcp-coder",
            issue_number=123,
        )
        assert str(path).endswith("mcp-coder_123")

    def test_get_working_folder_path_sanitizes_repo_name(self) -> None:
        """Sanitizes repo name in folder path."""
        path = get_working_folder_path(
            workspace_base="/home/user/projects",
            repo_name="my repo!@#$",
            issue_number=456,
        )
        # Should sanitize to 'my-repo'
        assert "my-repo_456" in str(path)

    def test_create_working_folder_new(self, tmp_path: Path) -> None:
        """Creates folder when doesn't exist."""
        folder = tmp_path / "new_folder"
        result = create_working_folder(folder)
        assert result is True
        assert folder.exists()

    def test_create_working_folder_exists(self, tmp_path: Path) -> None:
        """Returns False when folder exists."""
        folder = tmp_path / "existing"
        folder.mkdir()
        result = create_working_folder(folder)
        assert result is False

    def test_create_working_folder_nested(self, tmp_path: Path) -> None:
        """Creates nested directories."""
        folder = tmp_path / "a" / "b" / "c"
        result = create_working_folder(folder)
        assert result is True
        assert folder.exists()


class TestGetWorkingFolderPathSuffixAware:
    """Test suffix-aware folder naming in get_working_folder_path."""

    def test_returns_base_when_available(self, tmp_path: Path) -> None:
        """No conflict, returns workspace_base/repo_123."""
        path = get_working_folder_path(
            workspace_base=str(tmp_path),
            repo_name="repo",
            issue_number=123,
        )
        assert path == tmp_path / "repo_123"

    def test_suffix_when_base_exists_on_disk(self, tmp_path: Path) -> None:
        """Base folder exists on disk, returns -folder2 suffix."""
        (tmp_path / "repo_123").mkdir()
        path = get_working_folder_path(
            workspace_base=str(tmp_path),
            repo_name="repo",
            issue_number=123,
        )
        assert path == tmp_path / "repo_123-folder2"

    def test_suffix_when_base_in_to_be_deleted(self, tmp_path: Path) -> None:
        """Base name in .to_be_deleted file, returns -folder2 suffix."""
        (tmp_path / ".to_be_deleted").write_text("repo_123\n")
        path = get_working_folder_path(
            workspace_base=str(tmp_path),
            repo_name="repo",
            issue_number=123,
        )
        assert path == tmp_path / "repo_123-folder2"

    def test_skips_occupied_suffixes(self, tmp_path: Path) -> None:
        """Base + folder2 occupied, returns -folder3."""
        (tmp_path / "repo_123").mkdir()
        (tmp_path / "repo_123-folder2").mkdir()
        path = get_working_folder_path(
            workspace_base=str(tmp_path),
            repo_name="repo",
            issue_number=123,
        )
        assert path == tmp_path / "repo_123-folder3"

    def test_checks_both_disk_and_registry(self, tmp_path: Path) -> None:
        """Base on disk, folder2 in .to_be_deleted, returns folder3."""
        (tmp_path / "repo_123").mkdir()
        (tmp_path / ".to_be_deleted").write_text("repo_123-folder2\n")
        path = get_working_folder_path(
            workspace_base=str(tmp_path),
            repo_name="repo",
            issue_number=123,
        )
        assert path == tmp_path / "repo_123-folder3"

    def test_raises_when_all_slots_exhausted(self, tmp_path: Path) -> None:
        """Base + folder2-9 all occupied, raises ValueError."""
        (tmp_path / "repo_123").mkdir()
        for i in range(2, 10):
            (tmp_path / f"repo_123-folder{i}").mkdir()
        with pytest.raises(ValueError, match="All folder slots exhausted"):
            get_working_folder_path(
                workspace_base=str(tmp_path),
                repo_name="repo",
                issue_number=123,
            )

    def test_unchanged_when_no_conflicts(self) -> None:
        """Clean workspace with no .to_be_deleted file returns base name."""
        path = get_working_folder_path(
            workspace_base="/nonexistent/workspace",
            repo_name="mcp-coder",
            issue_number=42,
        )
        assert str(path).endswith("mcp-coder_42")

    def test_with_sanitized_repo_name(self, tmp_path: Path) -> None:
        """Repo name with special chars sanitized, suffix logic works."""
        # sanitize_folder_name turns "my repo!@#$" into "my-repo"
        sanitized = "my-repo"
        (tmp_path / f"{sanitized}_456").mkdir()
        path = get_working_folder_path(
            workspace_base=str(tmp_path),
            repo_name="my repo!@#$",
            issue_number=456,
        )
        assert path == tmp_path / f"{sanitized}_456-folder2"
