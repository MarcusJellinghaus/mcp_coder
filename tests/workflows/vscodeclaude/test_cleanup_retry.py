import os
import shutil
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.utils.folder_deletion import DeletionResult
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    INACTIVE_CONFIRM_SECONDS,
)
from mcp_coder.workflows.vscodeclaude.cleanup import (
    cleanup_stale_sessions,
    delete_session_folder,
)
from mcp_coder.workflows.vscodeclaude.detection import queued_folder_deletable
from mcp_coder.workflows.vscodeclaude.helpers import (
    TO_BE_DELETED_FILENAME,
    load_to_be_deleted,
)
from mcp_coder.workflows.vscodeclaude.macos_windows import OpenWorkspaces
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions
from mcp_coder.workflows.vscodeclaude.types import (
    LivenessRule,
    SessionAction,
    WindowCheck,
)
from tests.workflows.vscodeclaude._detection_helpers import DETECTION, _force_windows
from tests.workflows.vscodeclaude.test_cleanup import (
    _assessment,
    _patch_sessions_file,
    _session,
)

pytestmark = pytest.mark.usefixtures("queued_deletable")

_SAFE_DELETE = "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder"
_DELETABLE = "mcp_coder.workflows.vscodeclaude.cleanup.queued_folder_deletable"


class TestSoftDeleteAndRetry:
    """Lock-failure veto and the assessment-driven ``.to_be_deleted`` retry loop."""

    def test_cleanup_retries_to_be_deleted_entries(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Retry-deletes a queued folder with no assessment, removes entry on success."""
        from mcp_coder.workflows.vscodeclaude.helpers import (
            TO_BE_DELETED_FILENAME,
            load_to_be_deleted,
        )

        folder = tmp_path / "old-session"
        folder.mkdir()
        (folder / "somefile.txt").write_text("data")
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("old-session\n")

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [],
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            lambda path: DeletionResult(success=True),
        )

        result = cleanup_stale_sessions(workspace_base=str(tmp_path), assessments={})

        assert load_to_be_deleted(str(tmp_path)) == set()
        assert result == {"deleted": [], "skipped": []}

    def test_cleanup_retry_removes_stale_entry_if_folder_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Drops a ``.to_be_deleted`` entry when no assessment + folder is gone."""
        from mcp_coder.workflows.vscodeclaude.helpers import (
            TO_BE_DELETED_FILENAME,
            load_to_be_deleted,
        )

        (tmp_path / TO_BE_DELETED_FILENAME).write_text("gone-session\n")

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [],
        )

        cleanup_stale_sessions(workspace_base=str(tmp_path), assessments={})

        assert load_to_be_deleted(str(tmp_path)) == set()

    def test_cleanup_retry_spares_live_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A queued folder whose assessment is active is spared and left queued.

        Title hit / cmdline miss: the assessment is ``verdict.active`` even though
        the cmdline-only check would have missed. safe_delete_folder is never
        invoked and the entry stays in the queue (closes the second #38 door).
        """
        from mcp_coder.workflows.vscodeclaude.helpers import (
            TO_BE_DELETED_FILENAME,
            load_to_be_deleted,
        )

        folder_name = "live-session"
        folder = tmp_path / folder_name
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text(f"{folder_name}\n")

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [],
        )

        safe_delete_calls: list[Path] = []

        def mock_safe_delete(path: Path) -> DeletionResult:
            safe_delete_calls.append(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )

        assessments = {
            str(folder): _assessment(
                folder, active=True, action=SessionAction.KEEP_ACTIVE, reason="active"
            )
        }
        cleanup_stale_sessions(workspace_base=str(tmp_path), assessments=assessments)

        # Live folder spared: never deleted, entry stays queued.
        assert safe_delete_calls == []
        assert folder.exists()
        assert load_to_be_deleted(str(tmp_path)) == {folder_name}

    @pytest.mark.parametrize(
        "seconds", [INACTIVE_CONFIRM_SECONDS, INACTIVE_CONFIRM_SECONDS * 2]
    )
    def test_cleanup_retry_inactive_assessment_retries_delete(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seconds: float
    ) -> None:
        """Inactive long enough + folder present -> retry safe_delete_folder."""
        from mcp_coder.workflows.vscodeclaude.helpers import (
            TO_BE_DELETED_FILENAME,
            load_to_be_deleted,
        )

        folder_name = "dead-session"
        folder = tmp_path / folder_name
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text(f"{folder_name}\n")

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [],
        )

        safe_delete_calls: list[Path] = []

        def mock_safe_delete(path: Path) -> DeletionResult:
            safe_delete_calls.append(path)
            shutil.rmtree(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )

        assessments = {
            str(folder): _assessment(
                folder, action=SessionAction.DELETE, inactive_seconds=seconds
            )
        }
        cleanup_stale_sessions(workspace_base=str(tmp_path), assessments=assessments)

        assert safe_delete_calls == [folder]
        assert load_to_be_deleted(str(tmp_path)) == set()

    @pytest.mark.parametrize(
        ("rule", "seconds"),
        [
            (LivenessRule.NO_WINDOW, INACTIVE_CONFIRM_SECONDS),
            (LivenessRule.NO_MATCH, None),
            (LivenessRule.NO_MATCH, INACTIVE_CONFIRM_SECONDS - 1),
        ],
        ids=["no_window", "unstamped", "under_confirm_time"],
    )
    def test_cleanup_retry_guarded_assessment_spares_folder(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        rule: LivenessRule,
        seconds: float | None,
    ) -> None:
        """NO_WINDOW or inactive too briefly -> not deleted, stays queued."""
        from mcp_coder.workflows.vscodeclaude.helpers import (
            TO_BE_DELETED_FILENAME,
            load_to_be_deleted,
        )

        folder_name = "guarded-session"
        folder = tmp_path / folder_name
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text(f"{folder_name}\n")

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [],
        )

        safe_delete_calls: list[Path] = []

        def mock_safe_delete(path: Path) -> DeletionResult:
            safe_delete_calls.append(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )

        assessments = {
            str(folder): _assessment(
                folder,
                action=SessionAction.SKIP,
                rule=rule,
                inactive_seconds=seconds,
            )
        }
        cleanup_stale_sessions(workspace_base=str(tmp_path), assessments=assessments)

        assert safe_delete_calls == []
        assert folder.exists()
        assert load_to_be_deleted(str(tmp_path)) == {folder_name}

    def test_delete_session_folder_lock_veto(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Locked clean folder, dead session: workspace retained, session tracked.

        Failed delete -> entry queued in ``.to_be_deleted``, the workspace file is
        NOT unlinked, ``remove_session`` is NEVER called, returns False.
        """
        from mcp_coder.workflows.vscodeclaude.helpers import load_to_be_deleted

        folder = tmp_path / "locked-session"
        folder.mkdir()
        workspace_file = tmp_path / "locked-session.code-workspace"
        workspace_file.write_text("{}")

        session = _session(folder, issue_number=42)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            lambda path: DeletionResult(success=False),
        )

        removed_sessions: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            removed_sessions.append,
        )

        result = delete_session_folder(session, workspace_base=str(tmp_path))

        assert result is False
        # Lock veto: workspace file retained.
        assert workspace_file.exists()
        # Entry queued for retry.
        assert "locked-session" in load_to_be_deleted(str(tmp_path))
        # Session stays tracked.
        assert removed_sessions == []

    def test_delete_session_folder_workspace_only_after_folder_gone(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Workspace file removed only AFTER successful folder deletion."""
        folder = tmp_path / "session-ws"
        folder.mkdir()
        workspace_file = tmp_path / "session-ws.code-workspace"
        workspace_file.write_text("{}")

        session = _session(folder, issue_number=44)

        def mock_safe_delete(path: Path) -> DeletionResult:
            shutil.rmtree(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            lambda f: None,
        )

        result = delete_session_folder(session, workspace_base=str(tmp_path))

        assert result is True
        assert not folder.exists()
        assert not workspace_file.exists()

    def test_delete_session_folder_handles_workspace_file_deletion_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Workspace file unlink raises OSError after folder deletion -> still True."""
        folder = tmp_path / "session-oserr"
        folder.mkdir()
        workspace_file = tmp_path / "session-oserr.code-workspace"
        workspace_file.write_text("{}")

        session = _session(folder, issue_number=45)

        original_unlink = Path.unlink

        def mock_unlink(self_path: Path, missing_ok: bool = False) -> None:
            if self_path == workspace_file:
                raise OSError("Permission denied")
            original_unlink(self_path, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", mock_unlink)

        def mock_safe_delete(path: Path) -> DeletionResult:
            shutil.rmtree(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            lambda f: None,
        )

        result = delete_session_folder(session, workspace_base=str(tmp_path))

        assert result is True
        assert not folder.exists()

    def test_delete_session_folder_folder_already_gone_removes_workspace_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Folder gone before the call -> workspace file and record removed."""
        folder = tmp_path / "session-gone"
        workspace_file = tmp_path / "session-gone.code-workspace"
        workspace_file.write_text("{}")

        session = _session(folder, issue_number=46)

        removed_sessions: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            removed_sessions.append,
        )

        result = delete_session_folder(session, workspace_base=str(tmp_path))

        assert result is True
        assert not workspace_file.exists()
        assert removed_sessions == [str(folder)]

    def test_delete_session_folder_folder_gone_workspace_unlink_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Folder gone, unlink raises PermissionError -> warning, record removed."""
        folder = tmp_path / "session-gone-locked"
        workspace_file = tmp_path / "session-gone-locked.code-workspace"
        workspace_file.write_text("{}")

        session = _session(folder, issue_number=47)

        original_unlink = Path.unlink

        def mock_unlink(self_path: Path, missing_ok: bool = False) -> None:
            if self_path == workspace_file:
                raise PermissionError("locked")
            original_unlink(self_path, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", mock_unlink)

        removed_sessions: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            removed_sessions.append,
        )

        with caplog.at_level("WARNING", logger="mcp_coder.workflows.vscodeclaude"):
            result = delete_session_folder(session, workspace_base=str(tmp_path))

        assert result is True
        assert removed_sessions == [str(folder)]
        assert "Failed to delete workspace file" in caplog.text

    def test_cleanup_soft_delete_then_retry_succeeds(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """First pass: delete fails -> entry queued. Second pass: retry succeeds."""
        from mcp_coder.workflows.vscodeclaude.helpers import load_to_be_deleted

        sessions_file = tmp_path / "sessions.json"
        folder = tmp_path / "retry-session"
        folder.mkdir()
        (folder / "file.txt").write_text("content")
        session = _session(folder, issue_number=50)
        _patch_sessions_file(monkeypatch, sessions_file, [session])

        call_count = 0

        def fail_then_succeed(path: Path) -> DeletionResult:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return DeletionResult(success=False)
            shutil.rmtree(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            fail_then_succeed,
        )

        # First pass: a stale DELETE session whose folder deletion fails.
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (session, _assessment(folder, action=SessionAction.DELETE))
            ],
        )

        cleanup_stale_sessions(workspace_base=str(tmp_path), assessments={})

        assert "retry-session" in load_to_be_deleted(str(tmp_path))

        # Second pass: no new stale sessions; retry loop picks up the entry.
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [],
        )
        folder.mkdir(exist_ok=True)
        (folder / "file.txt").write_text("content")

        cleanup_stale_sessions(workspace_base=str(tmp_path), assessments={})

        assert load_to_be_deleted(str(tmp_path)) == set()
        assert not folder.exists()


def _rmtree_delete(path: Path) -> DeletionResult:
    shutil.rmtree(path)
    return DeletionResult(success=True)


class TestExcludeRepos:
    """Sessions of excluded repos are neither cleaned nor retried."""

    _EXCLUDE = frozenset({"owner/repo2"})

    def test_stale_pass_skips_excluded_repo(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        folder1 = tmp_path / "repo1-session"
        folder2 = tmp_path / "repo2-session"
        folder1.mkdir()
        folder2.mkdir()
        session1 = _session(folder1, issue_number=1)
        session1["repo"] = "owner/repo1"
        session2 = _session(folder2, issue_number=2)
        session2["repo"] = "owner/repo2"
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [session1, session2]
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            _rmtree_delete,
        )
        assessments = {
            str(folder1): _assessment(folder1, action=SessionAction.DELETE),
            str(folder2): _assessment(folder2, action=SessionAction.DELETE),
        }

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path),
            assessments=assessments,
            exclude_repos=self._EXCLUDE,
        )

        assert result == {"deleted": [str(folder1)], "skipped": []}
        assert not folder1.exists()
        assert folder2.exists()
        assert str(folder2) not in capsys.readouterr().out

    def test_retry_leaves_excluded_repo_entry_queued(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from mcp_coder.workflows.vscodeclaude.helpers import (
            TO_BE_DELETED_FILENAME,
            load_to_be_deleted,
        )

        folder = tmp_path / "repo2-queued"
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("repo2-queued\n")
        session = _session(folder, issue_number=2)
        session["repo"] = "owner/repo2"
        _patch_sessions_file(monkeypatch, tmp_path / "sessions.json", [session])
        safe_delete_calls: list[Path] = []

        def mock_safe_delete(path: Path) -> DeletionResult:
            safe_delete_calls.append(path)
            return _rmtree_delete(path)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )
        assessments = {str(folder): _assessment(folder, action=SessionAction.DELETE)}

        cleanup_stale_sessions(
            workspace_base=str(tmp_path),
            assessments=assessments,
            exclude_repos=self._EXCLUDE,
        )

        assert safe_delete_calls == []
        assert folder.exists()
        assert load_to_be_deleted(str(tmp_path)) == {"repo2-queued"}

    def test_retry_deletes_entry_without_session(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from mcp_coder.workflows.vscodeclaude.helpers import (
            TO_BE_DELETED_FILENAME,
            load_to_be_deleted,
        )

        folder = tmp_path / "orphan-queued"
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("orphan-queued\n")
        _patch_sessions_file(monkeypatch, tmp_path / "sessions.json", [])
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            _rmtree_delete,
        )

        cleanup_stale_sessions(
            workspace_base=str(tmp_path),
            assessments={},
            exclude_repos=self._EXCLUDE,
        )

        assert not folder.exists()
        assert load_to_be_deleted(str(tmp_path)) == set()


class TestQueuedFolderNotDeletable:
    """Where windows can't be checked, queued folders wait."""

    @pytest.mark.parametrize("assessed", [True, False])
    def test_retry_keeps_folder_queued(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assessed: bool
    ) -> None:
        folder = tmp_path / "queued"
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("queued\n")
        _patch_sessions_file(monkeypatch, tmp_path / "sessions.json", [])
        asked: list[Path] = []

        def not_deletable(workspace_file: Path) -> bool:
            asked.append(workspace_file)
            return False

        monkeypatch.setattr(_DELETABLE, not_deletable)
        monkeypatch.setattr(_SAFE_DELETE, _rmtree_delete)
        assessments = (
            {str(folder): _assessment(folder, action=SessionAction.SKIP)}
            if assessed
            else {}
        )

        cleanup_stale_sessions(str(tmp_path), assessments)

        assert asked == [tmp_path / "queued.code-workspace"]
        assert folder.exists()
        assert load_to_be_deleted(str(tmp_path)) == {"queued"}

    def test_retry_still_drops_entry_of_gone_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("gone\n")
        _patch_sessions_file(monkeypatch, tmp_path / "sessions.json", [])
        monkeypatch.setattr(_DELETABLE, lambda workspace_file: False)

        cleanup_stale_sessions(str(tmp_path), {})

        assert load_to_be_deleted(str(tmp_path)) == set()

    def test_failed_delete_without_queueing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "locked"
        folder.mkdir()
        session = _session(folder, issue_number=1)
        sessions_file = tmp_path / "sessions.json"
        _patch_sessions_file(monkeypatch, sessions_file, [session])
        monkeypatch.setattr(_SAFE_DELETE, lambda path: DeletionResult(success=False))

        result = delete_session_folder(
            session, workspace_base=str(tmp_path), queue_on_failure=False
        )

        assert result is False
        assert load_to_be_deleted(str(tmp_path)) == set()
        assert str(folder) in [s["folder"] for s in load_sessions()["sessions"]]


@pytest.mark.parametrize("has_win32gui", [True, False])
def test_queued_folder_deletable_needs_win32gui(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, has_win32gui: bool
) -> None:
    _force_windows(monkeypatch, enabled=has_win32gui)
    monkeypatch.setattr(f"{DETECTION}.platform.system", lambda: "Linux")
    scan = MagicMock()
    monkeypatch.setattr(f"{DETECTION}.scan_open_workspaces", scan)

    assert queued_folder_deletable(tmp_path / "s.code-workspace") is has_win32gui
    scan.assert_not_called()


@pytest.mark.parametrize("assessed", [True, False])
@pytest.mark.parametrize("check", ["closed", "possibly_open", "cant_tell"])
def test_retry_on_macos_deletes_only_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    check: WindowCheck,
    assessed: bool,
) -> None:
    folder = tmp_path / "queued"
    folder.mkdir()
    (tmp_path / TO_BE_DELETED_FILENAME).write_text("queued\n")
    _patch_sessions_file(monkeypatch, tmp_path / "sessions.json", [])
    targets = (
        frozenset({os.path.realpath(tmp_path / "queued.code-workspace").casefold()})
        if check == "possibly_open"
        else frozenset()
    )
    scan = OpenWorkspaces(targets, check != "cant_tell", None)
    _force_windows(monkeypatch, enabled=False)
    monkeypatch.setattr(f"{DETECTION}.platform.system", lambda: "Darwin")
    monkeypatch.setattr(f"{DETECTION}.scan_open_workspaces", lambda: scan)
    # The real check, in place of the module's ``queued_deletable`` stand-in.
    monkeypatch.setattr(_DELETABLE, queued_folder_deletable)
    monkeypatch.setattr(_SAFE_DELETE, _rmtree_delete)
    assessments = (
        {str(folder): _assessment(folder, action=SessionAction.SKIP)}
        if assessed
        else {}
    )

    cleanup_stale_sessions(str(tmp_path), assessments)

    closed = check == "closed"
    assert folder.exists() is not closed
    assert load_to_be_deleted(str(tmp_path)) == (set() if closed else {"queued"})
