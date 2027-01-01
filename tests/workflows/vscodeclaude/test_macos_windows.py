"""Tests for the macOS window detection: silent check and ``code --status``."""

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import psutil
import pytest

from mcp_coder.utils.subprocess_runner import CommandOptions, CommandResult, prepare_env
from mcp_coder.workflows.vscodeclaude import macos_windows
from mcp_coder.workflows.vscodeclaude.macos_windows import (
    Answer,
    CodeStatus,
    OpenWorkspaces,
    check_window,
    clear_window_memory,
    forget,
    read_code_status,
    recall,
    remember,
    scan_open_workspaces,
)

from ._code_status_samples import (
    NO_WINDOW_OUTPUT,
    PARENTHESES_TITLE,
    SESSION_TITLE,
    SESSION_WINDOWS_OUTPUT,
    UNKNOWN_OUTPUT,
)

HEX_ID = "0123456789abcdef0123456789abcdef"


def _process(
    name: str = "Code",
    files: tuple[Path, ...] = (),
    open_files_error: Exception | None = None,
    exe: str = "/Applications/Visual Studio Code.app/Contents/MacOS/Electron",
    exe_error: Exception | None = None,
) -> MagicMock:
    proc = MagicMock()
    proc.info = {"name": name}
    proc.open_files.return_value = [SimpleNamespace(path=str(f)) for f in files]
    proc.open_files.side_effect = open_files_error
    proc.exe.return_value = exe
    proc.exe.side_effect = exe_error
    return proc


def _set_processes(monkeypatch: pytest.MonkeyPatch, *processes: MagicMock) -> None:
    monkeypatch.setattr(psutil, "process_iter", lambda *_a, **_k: iter(processes))


def _storage(root: Path, storage_id: str, content: str | None) -> Path:
    """Create a workspaceStorage entry and return its ``state.vscdb``."""
    entry = root / "Code" / "User" / "workspaceStorage" / storage_id
    entry.mkdir(parents=True)
    if content is not None:
        (entry / "workspace.json").write_text(content, encoding="utf-8")
    return entry / "state.vscdb"


def _entry_for(
    root: Path, target: Path, key: str = "workspace", storage_id: str = HEX_ID
) -> Path:
    return _storage(root, storage_id, json.dumps({key: target.as_uri()}))


@pytest.fixture
def workspace_file(tmp_path: Path) -> Path:
    path = tmp_path / "repo_262.code-workspace"
    path.write_text("{}", encoding="utf-8")
    return path


class TestScan:
    """Silent check of the files VS Code holds open."""

    def test_no_code_process_is_closed(
        self, monkeypatch: pytest.MonkeyPatch, workspace_file: Path
    ) -> None:
        other = _process(name="Code Helper")
        _set_processes(monkeypatch, other)

        scan = scan_open_workspaces()

        assert scan == OpenWorkspaces(frozenset(), True, None)
        assert check_window(scan, workspace_file) == "closed"
        other.open_files.assert_not_called()

    def test_session_file_not_open_is_closed(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, workspace_file: Path
    ) -> None:
        db = _entry_for(tmp_path, tmp_path / "other.code-workspace")
        _set_processes(monkeypatch, _process(files=(db,)))

        scan = scan_open_workspaces()

        assert scan.complete
        assert check_window(scan, workspace_file) == "closed"

    @pytest.mark.parametrize("key", ["workspace", "folder"])
    def test_session_file_open_is_possibly_open(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        workspace_file: Path,
        key: str,
    ) -> None:
        db = _entry_for(tmp_path, workspace_file, key=key)
        _set_processes(monkeypatch, _process(files=(db,)))

        scan = scan_open_workspaces()

        assert check_window(scan, workspace_file) == "possibly_open"
        assert scan.code_app == Path("/Applications/Visual Studio Code.app")

    @pytest.mark.parametrize(
        "error", [psutil.AccessDenied(1), OSError("cannot list files")]
    )
    def test_unreadable_process_cannot_tell(
        self,
        monkeypatch: pytest.MonkeyPatch,
        workspace_file: Path,
        error: Exception,
    ) -> None:
        _set_processes(monkeypatch, _process(open_files_error=error))

        scan = scan_open_workspaces()

        assert not scan.complete
        assert check_window(scan, workspace_file) == "cant_tell"

    def test_vanished_process_is_skipped(
        self, monkeypatch: pytest.MonkeyPatch, workspace_file: Path
    ) -> None:
        _set_processes(monkeypatch, _process(open_files_error=psutil.NoSuchProcess(1)))

        assert check_window(scan_open_workspaces(), workspace_file) == "closed"

    @pytest.mark.parametrize(
        "content",
        [None, "not json", "[]", "{}", '{"workspace": {"id": 1}}'],
    )
    def test_unidentified_entry_cannot_tell(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        workspace_file: Path,
        content: str | None,
    ) -> None:
        db = _storage(tmp_path, HEX_ID, content)
        _set_processes(monkeypatch, _process(files=(db,)))

        assert check_window(scan_open_workspaces(), workspace_file) == "cant_tell"

    def test_open_session_wins_over_incomplete_scan(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, workspace_file: Path
    ) -> None:
        db = _entry_for(tmp_path, workspace_file)
        _set_processes(
            monkeypatch,
            _process(open_files_error=psutil.AccessDenied(1)),
            _process(files=(db,)),
        )

        assert check_window(scan_open_workspaces(), workspace_file) == "possibly_open"

    @pytest.mark.parametrize("storage_id", ["1735689600000", "ext-dev"])
    def test_numeric_and_non_hex_ids_are_ignored(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        workspace_file: Path,
        storage_id: str,
    ) -> None:
        db = _storage(tmp_path, storage_id, None)
        _set_processes(monkeypatch, _process(files=(db,)))

        scan = scan_open_workspaces()

        assert scan.complete
        assert check_window(scan, workspace_file) == "closed"

    @pytest.mark.parametrize(
        "relative",
        [
            "Code/User/globalStorage/state.vscdb",
            "Code/User/sharedStorage/state.vscdb",
            f"Code/User/workspaceStorage/{HEX_ID}/other.db",
            f"Other/User/workspaceStorage/{HEX_ID}/state.vscdb",
        ],
    )
    def test_other_open_files_are_ignored(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        workspace_file: Path,
        relative: str,
    ) -> None:
        _set_processes(monkeypatch, _process(files=(tmp_path / relative,)))

        scan = scan_open_workspaces()

        assert scan.complete
        assert check_window(scan, workspace_file) == "closed"

    def test_percent_encoded_uri(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        target = tmp_path / "my folder #1" / "repo.code-workspace"
        db = _entry_for(tmp_path, target)
        _set_processes(monkeypatch, _process(files=(db,)))

        assert "%20" in target.as_uri()
        assert check_window(scan_open_workspaces(), target) == "possibly_open"

    def test_case_difference(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, workspace_file: Path
    ) -> None:
        db = _entry_for(tmp_path, tmp_path / workspace_file.name.upper())
        _set_processes(monkeypatch, _process(files=(db,)))

        assert check_window(scan_open_workspaces(), workspace_file) == "possibly_open"

    @pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges")
    def test_symlinked_folder(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        real = tmp_path / "real"
        real.mkdir()
        link = tmp_path / "link"
        link.symlink_to(real, target_is_directory=True)
        db = _entry_for(tmp_path, link / "repo.code-workspace")
        _set_processes(monkeypatch, _process(files=(db,)))

        scan = scan_open_workspaces()

        assert check_window(scan, real / "repo.code-workspace") == "possibly_open"

    def test_remote_uri_never_matches(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, workspace_file: Path
    ) -> None:
        uri = f"vscode-remote://ssh-remote%2Bhost{workspace_file.as_posix()}"
        db = _storage(tmp_path, HEX_ID, json.dumps({"workspace": uri}))
        _set_processes(monkeypatch, _process(files=(db,)))

        scan = scan_open_workspaces()

        assert scan.complete
        assert check_window(scan, workspace_file) == "closed"

    @pytest.mark.parametrize(
        "process",
        [
            _process(exe_error=psutil.AccessDenied(1)),
            _process(exe="/usr/share/code/code"),
        ],
    )
    def test_unknown_app_bundle(
        self, monkeypatch: pytest.MonkeyPatch, process: MagicMock
    ) -> None:
        _set_processes(monkeypatch, process)

        scan = scan_open_workspaces()

        assert scan.code_app is None
        assert scan.complete


class TestWindowMemory:
    """Remembered answers, with the limits on how long they last."""

    @pytest.fixture
    def clock(self, monkeypatch: pytest.MonkeyPatch) -> list[float]:
        now = [100.0]
        monkeypatch.setattr(
            macos_windows, "time", SimpleNamespace(monotonic=lambda: now[0])
        )
        return now

    @pytest.mark.parametrize("answer", list(Answer))
    def test_recall_gives_answer_and_age(
        self, clock: list[float], answer: Answer
    ) -> None:
        remember("a", answer)
        clock[0] += 5

        assert recall("a") == (answer, 5.0)
        assert recall("b") is None

    @pytest.mark.parametrize(
        ("answer", "kept"),
        [(Answer.LISTED, True), (Answer.CANT_TELL, False), (Answer.FAILED, False)],
    )
    def test_only_listed_outlasts_30_minutes(
        self, clock: list[float], answer: Answer, kept: bool
    ) -> None:
        remember("a", answer)
        clock[0] += macos_windows.ASK_AGAIN_SECONDS

        assert (recall("a") is not None) is kept

    def test_forget_and_clear(self) -> None:
        remember("a", Answer.LISTED)
        remember("b", Answer.FAILED)

        forget("a")
        forget("unknown")

        assert recall("a") is None
        assert recall("b") is not None
        clear_window_memory()
        assert recall("b") is None


def _patch_run(
    monkeypatch: pytest.MonkeyPatch,
    stdout: str = "",
    **result: Any,
) -> MagicMock:
    run = MagicMock(
        return_value=CommandResult(
            return_code=result.pop("return_code", 0),
            stdout=stdout,
            stderr="",
            timed_out=result.pop("timed_out", False),
            **result,
        )
    )
    monkeypatch.setattr(macos_windows, "execute_subprocess", run)
    return run


class TestReadCodeStatus:
    """Asking VS Code which windows it has."""

    APP = Path("/Applications/Visual Studio Code.app")

    def test_window_titles_including_parentheses(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        run = _patch_run(monkeypatch, SESSION_WINDOWS_OUTPUT)

        status = read_code_status(self.APP)

        assert status == CodeStatus((SESSION_TITLE, PARENTHESES_TITLE), True)
        command, options = run.call_args.args
        assert command == [
            str(self.APP / "Contents/Resources/app/bin/code"),
            "--status",
        ]
        assert options.timeout_seconds == 10

    def test_header_without_window(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _patch_run(monkeypatch, NO_WINDOW_OUTPUT)

        assert read_code_status(self.APP) == CodeStatus((), True)

    def test_exit_code_is_ignored(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _patch_run(monkeypatch, NO_WINDOW_OUTPUT, return_code=1)

        assert read_code_status(self.APP) == CodeStatus((), True)

    @pytest.mark.parametrize("stdout", ["", UNKNOWN_OUTPUT])
    def test_unknown_output_cannot_tell(
        self, monkeypatch: pytest.MonkeyPatch, stdout: str
    ) -> None:
        _patch_run(monkeypatch, stdout)

        assert read_code_status(self.APP) is None

    def test_timeout_cannot_tell(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _patch_run(
            monkeypatch,
            SESSION_WINDOWS_OUTPUT,
            timed_out=True,
            execution_error="Process timed out after 10 seconds",
        )

        assert read_code_status(self.APP) is None

    def test_missing_code_cannot_tell(self, tmp_path: Path) -> None:
        assert read_code_status(tmp_path / "Visual Studio Code.app") is None

    def test_unknown_app_cannot_tell(self, monkeypatch: pytest.MonkeyPatch) -> None:
        run = _patch_run(monkeypatch, SESSION_WINDOWS_OUTPUT)

        assert read_code_status(None) is None
        run.assert_not_called()

    def test_environment_holds_only_path_and_home(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PATH", "/usr/bin")
        monkeypatch.setenv("HOME", "/Users/someone")
        monkeypatch.setenv("GITHUB_TOKEN", "secret")
        run = _patch_run(monkeypatch, NO_WINDOW_OUTPUT)

        read_code_status(self.APP)

        command, options = run.call_args.args
        assert isinstance(options, CommandOptions)
        env = prepare_env(command, options.env, options.env_remove)
        assert env == {"PATH": "/usr/bin", "HOME": "/Users/someone"}

    def test_only_window_titles_are_logged(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        _patch_run(monkeypatch, SESSION_WINDOWS_OUTPUT)

        with caplog.at_level(logging.DEBUG):
            read_code_status(self.APP)

        logged = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
        assert SESSION_TITLE in logged
        assert "process-line-secret" not in logged
        assert "process-list-entry" not in logged
