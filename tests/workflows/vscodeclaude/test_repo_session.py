"""Tests for repo sessions (no issue) and opening a ``local_path`` clone."""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import RepoIdentifier
from mcp_coder.workflows.vscodeclaude import repo_session, startup_script
from mcp_coder.workflows.vscodeclaude.cleanup import (
    _retry_to_be_deleted,
    cleanup_stale_sessions,
)
from mcp_coder.workflows.vscodeclaude.repo_session import (
    get_repo_folder_path,
    open_local_clone,
    prepare_and_launch_repo_session,
)
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions, warn_orphan_folders
from mcp_coder.workflows.vscodeclaude.types import (
    RepoVSCodeClaudeConfig,
    read_session_spec,
)

REPO_URL = "https://github.com/Owner/Coder.git"
CFG: RepoVSCodeClaudeConfig = {}
PID = 4242


@dataclass
class Launch:
    """Patched collaborators of ``repo_session``."""

    prepare: MagicMock
    launch: MagicMock
    is_git: MagicMock
    identifier: MagicMock
    rmtree: MagicMock
    sessions_file: Path
    calls: list[str] = field(default_factory=list)


@pytest.fixture(name="env")
def fixture_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Launch:
    """Patch git, checkout and VS Code; isolate the sessions file."""
    sessions_file = tmp_path / "state" / "sessions.json"
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
        lambda: sessions_file,
    )
    monkeypatch.setattr(startup_script, "get_mcp_coder_install_path", lambda: tmp_path)
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.workspace.platform.system", lambda: "Windows"
    )
    env = Launch(
        prepare=MagicMock(),
        launch=MagicMock(return_value=PID),
        is_git=MagicMock(return_value=True),
        identifier=MagicMock(return_value=RepoIdentifier("owner", "coder")),
        rmtree=MagicMock(),
        sessions_file=sessions_file,
    )
    monkeypatch.setattr(repo_session, "_prepare_checkout", env.prepare)
    monkeypatch.setattr(repo_session, "launch_vscode", env.launch)
    monkeypatch.setattr(repo_session, "is_git_repository", env.is_git)
    monkeypatch.setattr(repo_session, "get_repository_identifier", env.identifier)
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.repo_session.shutil.rmtree", env.rmtree
    )
    return env


def _tree(root: Path) -> dict[str, bytes]:
    """Map every file under ``root`` (recursive) to its content."""
    return {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }


def _workspace(folder: Path) -> dict[str, Any]:
    """Load the ``.code-workspace`` file written next to ``folder``."""
    path = folder.parent / f"{folder.name}.code-workspace"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def test_get_repo_folder_path_sanitizes_section() -> None:
    assert get_repo_folder_path("C:/ws", "my.repo") == Path("C:/ws/my-repo_repo")


def test_missing_folder_is_created_checked_out_and_launched(
    tmp_path: Path, env: Launch
) -> None:
    folder = tmp_path / "coder_repo"

    pid = prepare_and_launch_repo_session(folder, REPO_URL, CFG)

    assert pid == PID
    assert folder.is_dir()
    env.prepare.assert_called_once_with(folder, REPO_URL, None, CFG)
    ws = _workspace(folder)
    assert ws["folders"] == [{"path": str(folder.resolve())}]
    assert "[#" not in ws["settings"]["window.title"]
    env.launch.assert_called_once_with(
        folder.parent / "coder_repo.code-workspace", None
    )


def test_session_spec_has_no_issue(tmp_path: Path, env: Launch) -> None:
    folder = tmp_path / "coder_repo"

    prepare_and_launch_repo_session(folder, REPO_URL, CFG)

    spec = read_session_spec(folder)
    assert spec.issue_number is None
    assert spec.commands == []
    assert spec.is_intervention is False
    assert spec.issue_url == "https://github.com/Owner/Coder"
    assert (folder / ".vscode" / "tasks.json").is_file()
    assert (folder / ".vscodeclaude_start.bat").is_file()


def test_existing_empty_folder_is_kept_when_checkout_fails(
    tmp_path: Path, env: Launch
) -> None:
    folder = tmp_path / "coder_repo"
    folder.mkdir()
    env.prepare.side_effect = RuntimeError("clone failed")

    with pytest.raises(RuntimeError, match="clone failed"):
        prepare_and_launch_repo_session(folder, REPO_URL, CFG)

    env.prepare.assert_called_once_with(folder, REPO_URL, None, CFG)
    assert folder.is_dir()
    env.rmtree.assert_not_called()
    env.launch.assert_not_called()


def test_created_folder_is_removed_when_checkout_fails(
    tmp_path: Path, env: Launch
) -> None:
    folder = tmp_path / "coder_repo"
    env.prepare.side_effect = RuntimeError("clone failed")

    with pytest.raises(RuntimeError, match="clone failed"):
        prepare_and_launch_repo_session(folder, REPO_URL, CFG)

    env.rmtree.assert_called_once()
    assert env.rmtree.call_args.args[0] == folder
    env.launch.assert_not_called()


def test_failed_cleanup_is_logged_and_original_error_raised(
    tmp_path: Path, env: Launch, caplog: pytest.LogCaptureFixture
) -> None:
    folder = tmp_path / "coder_repo"
    env.prepare.side_effect = RuntimeError("clone failed")
    env.rmtree.side_effect = PermissionError("locked")

    with caplog.at_level(logging.WARNING):
        with pytest.raises(RuntimeError, match="clone failed"):
            prepare_and_launch_repo_session(folder, REPO_URL, CFG)

    assert "Failed to cleanup folder" in caplog.text


def test_existing_checkout_with_matching_remote_is_launched_without_checkout(
    tmp_path: Path, env: Launch
) -> None:
    folder = tmp_path / "coder_repo"
    folder.mkdir()
    (folder / "README.md").write_text("mine", encoding="utf-8")

    pid = prepare_and_launch_repo_session(folder, REPO_URL, CFG)

    assert pid == PID
    env.prepare.assert_not_called()
    env.identifier.assert_called_once_with(folder)
    assert (folder / ".vscodeclaude_session.json").is_file()
    assert (folder / "README.md").read_text(encoding="utf-8") == "mine"
    env.launch.assert_called_once()


@pytest.mark.parametrize(
    "remote",
    [RepoIdentifier("owner", "other"), None],
    ids=["other-repo", "no-origin"],
)
def test_existing_checkout_with_other_remote_is_refused(
    tmp_path: Path, env: Launch, remote: RepoIdentifier | None
) -> None:
    folder = tmp_path / "coder_repo"
    folder.mkdir()
    (folder / "README.md").write_text("mine", encoding="utf-8")
    before = _tree(folder)
    env.identifier.return_value = remote

    with pytest.raises(ValueError, match="owner/coder|Owner/Coder"):
        prepare_and_launch_repo_session(folder, REPO_URL, CFG)

    env.prepare.assert_not_called()
    env.launch.assert_not_called()
    env.rmtree.assert_not_called()
    assert _tree(folder) == before
    assert not (tmp_path / "coder_repo.code-workspace").exists()


def test_non_git_folder_with_content_is_refused(tmp_path: Path, env: Launch) -> None:
    folder = tmp_path / "coder_repo"
    folder.mkdir()
    (folder / "notes.txt").write_text("keep", encoding="utf-8")
    before = _tree(folder)
    env.is_git.return_value = False

    with pytest.raises(ValueError, match="not a git repository"):
        prepare_and_launch_repo_session(folder, REPO_URL, CFG)

    env.prepare.assert_not_called()
    env.identifier.assert_not_called()
    env.launch.assert_not_called()
    env.rmtree.assert_not_called()
    assert _tree(folder) == before


def test_launch_does_not_touch_sessions_file(
    tmp_path: Path, env: Launch, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_session = MagicMock()
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.add_session", add_session
    )

    prepare_and_launch_repo_session(tmp_path / "coder_repo", REPO_URL, CFG)

    add_session.assert_not_called()
    assert not env.sessions_file.exists()
    assert load_sessions()["sessions"] == []


def test_open_local_clone_writes_nothing(tmp_path: Path, env: Launch) -> None:
    clone = tmp_path / "clone"
    (clone / "src").mkdir(parents=True)
    (clone / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    before = _tree(tmp_path)

    pid = open_local_clone(clone)

    assert pid == PID
    assert _tree(tmp_path) == before
    env.launch.assert_called_once_with(clone)
    env.is_git.assert_not_called()
    env.prepare.assert_not_called()
    env.rmtree.assert_not_called()


def test_open_local_clone_refuses_missing_path(tmp_path: Path, env: Launch) -> None:
    with pytest.raises(ValueError, match="not a folder"):
        open_local_clone(tmp_path / "missing")

    env.launch.assert_not_called()


@pytest.fixture(name="repo_folder")
def fixture_repo_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo-session folder with a file in ``tmp_path``; no sessions recorded."""
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
        lambda: tmp_path / "no_sessions.json",
    )
    folder = tmp_path / "coder_repo"
    folder.mkdir()
    (folder / "file.txt").write_text("data", encoding="utf-8")
    return folder


class TestCleanupSurvival:
    """Cleanup and orphan detection never touch a repo-session folder."""

    def test_cleanup_stale_sessions_keeps_folder(
        self, tmp_path: Path, repo_folder: Path
    ) -> None:
        cleanup_stale_sessions(str(tmp_path), {}, dry_run=False)

        assert (repo_folder / "file.txt").is_file()

    def test_retry_to_be_deleted_keeps_folder(
        self, tmp_path: Path, repo_folder: Path
    ) -> None:
        _retry_to_be_deleted(str(tmp_path), {})

        assert (repo_folder / "file.txt").is_file()

    def test_warn_orphan_folders_ignores_folder(
        self, tmp_path: Path, repo_folder: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING):
            warn_orphan_folders(str(tmp_path), "owner/coder", 1, set(), set())

        assert repo_folder.is_dir()
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
