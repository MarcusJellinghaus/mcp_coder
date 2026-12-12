"""Tests for hub.core.actions.repo_extras: ``open_repo_session``, ``verify_repo``."""

from __future__ import annotations

import dataclasses
import threading
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.actions import ACTIONS, repo_extras
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.menu import VERIFY_COMMAND
from mcp_coder.hub.core.actions.repo_extras import (
    LOCAL_PATH_VERIFY_REASON,
    OPEN_REPO_SESSION,
    VERIFY_REPO,
    RepoFolder,
    open_repo_session_disabled,
    resolve_repo_folder,
    verify_repo_disabled,
)
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.utils.subprocess_runner import CommandResult
from tests.hub.builders import make_registry, make_repo_ref, make_snapshot
from tests.hub.conftest import EngineFactory, wait_for

REPO_A = RepoName("a")
REPO_B = RepoName("b")
NO_BASE = "workspace_base not configured in [vscodeclaude] section. Config file: x"


def _ctx(*, no_launch: bool = False, local_path: Path | None = None) -> ActionContext:
    ref = dataclasses.replace(make_repo_ref("a"), local_path=local_path)
    return ActionContext(
        options=HubOptions(no_launch=no_launch),
        settings=Settings({}),
        registry=RepoRegistry(refs=(ref,)),
        snapshot=make_snapshot(),
        repo=REPO_A,
    )


class Calls:
    """Records the calls of the patched collaborators of ``repo_extras``."""

    def __init__(self) -> None:
        self.base_loads = 0
        self.launched: list[tuple[Path, str, Any]] = []
        self.opened: list[Path] = []
        self.executed: list[tuple[list[str], dict[str, Any]]] = []
        self.started = threading.Event()


def _patch(  # pylint: disable=too-many-arguments
    monkeypatch: pytest.MonkeyPatch,
    *,
    base: Path | Exception,
    local_path: str | Exception | None = None,
    result: CommandResult | None = None,
    gate: threading.Event | None = None,
) -> Calls:
    calls = Calls()

    def fake_config_values(keys: list[tuple[str, str, Any]]) -> dict[Any, Any]:
        if isinstance(local_path, Exception):
            raise local_path
        return {(section, key): local_path for section, key, _ in keys}

    def fake_load() -> dict[str, Any]:
        calls.base_loads += 1
        if isinstance(base, Exception):
            raise base
        return {"workspace_base": str(base), "max_sessions": 3}

    def fake_launch(folder: Path, url: str, cfg: Any) -> int:
        calls.launched.append((folder, url, cfg))
        return 1

    def fake_open(path: Path) -> int:
        calls.opened.append(path)
        return 1

    def fake_execute(command: list[str], **kwargs: Any) -> CommandResult:
        calls.executed.append((command, kwargs))
        calls.started.set()
        if gate is not None:
            gate.wait(5)
        return result or CommandResult(
            return_code=0, stdout="ok\n", stderr="", timed_out=False
        )

    monkeypatch.setattr(repo_extras, "get_config_values", fake_config_values)
    monkeypatch.setattr(repo_extras, "load_vscodeclaude_config", fake_load)
    monkeypatch.setattr(repo_extras, "prepare_and_launch_repo_session", fake_launch)
    monkeypatch.setattr(repo_extras, "open_local_clone", fake_open)
    monkeypatch.setattr(repo_extras, "execute_command", fake_execute)
    monkeypatch.setattr(
        repo_extras, "load_repo_vscodeclaude_config", lambda name: {"repo": name}
    )
    return calls


# ---------------------------------------------------------------- registration


def test_both_actions_are_registered_repo_scoped_and_long_running() -> None:
    for action in (OPEN_REPO_SESSION, VERIFY_REPO):
        assert action in ACTIONS
        assert action.scope == "repo"
        assert action.long_running is True
    assert OPEN_REPO_SESSION.id == "open_repo_session"
    assert VERIFY_REPO.id == "verify_repo"
    assert OPEN_REPO_SESSION.applies(None, REPO_A, make_snapshot()) is True
    assert VERIFY_REPO.applies(None, None, make_snapshot()) is False


def test_one_action_per_repo_at_a_time(
    engine_factory: EngineFactory,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "a_repo").mkdir()
    gate = threading.Event()
    calls = _patch(monkeypatch, base=tmp_path, gate=gate)
    engine = engine_factory(
        actions=[VERIFY_REPO, OPEN_REPO_SESSION], repos=make_registry("a", "b")
    )
    engine.start()
    try:
        verify = engine.run_action("verify_repo", repo=REPO_A)
        wait_for(calls.started.is_set)
        rejected = engine.run_action("open_repo_session", repo=REPO_A).result(5)
        assert rejected.ok is False
        assert rejected.message == "repo is busy"
        other = engine.run_action("open_repo_session", repo=REPO_B).result(5)
        assert other.ok is True
        assert [launch[0] for launch in calls.launched] == [tmp_path / "b_repo"]
    finally:
        gate.set()
    assert verify.result(5).ok is True


# ---------------------------------------------------------------- resolver


def test_resolve_local_path_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, base=ValueError(NO_BASE))
    local = Path("C:/src/a")
    assert resolve_repo_folder(REPO_A, local) == RepoFolder(path=local, local=True)
    assert calls.base_loads == 0


def test_resolve_standard_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch(monkeypatch, base=tmp_path)
    assert resolve_repo_folder(REPO_A, None) == RepoFolder(
        path=tmp_path / "a_repo", local=False
    )


def test_resolve_without_base_returns_the_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(monkeypatch, base=ValueError(NO_BASE))
    assert resolve_repo_folder(REPO_A, None) == NO_BASE


# ---------------------------------------------------------------- disabled


def test_disabled_without_base_gives_the_config_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(monkeypatch, base=ValueError(NO_BASE))
    assert open_repo_session_disabled(REPO_A) == NO_BASE
    assert verify_repo_disabled(REPO_A) == NO_BASE


def test_disabled_with_standard_folder_is_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch(monkeypatch, base=tmp_path)
    assert open_repo_session_disabled(REPO_A) is None
    assert verify_repo_disabled(REPO_A) is None


def test_disabled_with_local_path_turns_off_verify_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(monkeypatch, base=ValueError(NO_BASE), local_path="C:/src/a")
    assert open_repo_session_disabled(REPO_A) is None
    assert verify_repo_disabled(REPO_A) == LOCAL_PATH_VERIFY_REASON


def test_disabled_config_error_is_a_reason_not_an_exception(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch(monkeypatch, base=tmp_path, local_path=ValueError("bad toml"))
    assert open_repo_session_disabled(REPO_A) == "bad toml"
    assert verify_repo_disabled(REPO_A) == "bad toml"


# ---------------------------------------------------------------- open


def test_open_with_no_launch_launches_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = _patch(monkeypatch, base=tmp_path)
    result = OPEN_REPO_SESSION.run(_ctx(no_launch=True), None)
    assert result.ok is False
    assert result.message == "--no-launch: no session opened"
    assert not calls.launched
    assert not calls.opened


def test_open_local_path_only_opens_the_clone(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = _patch(monkeypatch, base=tmp_path)
    local = tmp_path / "clone"
    result = OPEN_REPO_SESSION.run(_ctx(local_path=local), None)
    assert result.ok is True
    assert calls.opened == [local]
    assert not calls.launched


def test_open_standard_folder_launches_a_repo_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = _patch(monkeypatch, base=tmp_path)
    result = OPEN_REPO_SESSION.run(_ctx(), None)
    assert result.ok is True
    assert calls.launched == [
        (tmp_path / "a_repo", "https://github.com/owner/a", {"repo": "a"})
    ]
    assert not calls.opened


def test_open_without_base_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, base=ValueError(NO_BASE))
    result = OPEN_REPO_SESSION.run(_ctx(), None)
    assert result.ok is False
    assert result.message == NO_BASE
    assert not calls.launched


# ---------------------------------------------------------------- verify


def _verify(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, result: CommandResult
) -> tuple[Calls, Any]:
    (tmp_path / "a_repo").mkdir()
    calls = _patch(monkeypatch, base=tmp_path, result=result)
    return calls, VERIFY_REPO.run(_ctx(), None)


def test_verify_runs_in_the_folder_and_exit_0_is_ok(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls, result = _verify(
        monkeypatch,
        tmp_path,
        CommandResult(return_code=0, stdout="ok\n", stderr="", timed_out=False),
    )
    folder = str(tmp_path / "a_repo")
    assert calls.executed == [
        (
            [*VERIFY_COMMAND, "--project-dir", folder],
            {"cwd": folder, "timeout_seconds": 300},
        )
    ]
    assert result.ok is True
    assert result.payload == "ok\n"


def test_verify_exit_1_is_not_ok_with_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, result = _verify(
        monkeypatch,
        tmp_path,
        CommandResult(return_code=1, stdout="out\n", stderr="err\n", timed_out=False),
    )
    assert result.ok is False
    assert result.payload == "out\nerr\n"
    assert result.message == "verify a: exit 1"


def test_verify_timeout_is_not_ok(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, result = _verify(
        monkeypatch,
        tmp_path,
        CommandResult(return_code=-1, stdout="", stderr="", timed_out=True),
    )
    assert result.ok is False
    assert result.message == "verify timed out after 300 s"
    assert result.payload is None


def test_verify_missing_folder_asks_to_open_a_session_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = _patch(monkeypatch, base=tmp_path)
    result = VERIFY_REPO.run(_ctx(), None)
    assert result.ok is False
    assert result.message == "Open session first"
    assert not calls.executed


def test_verify_local_path_is_not_ok(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = _patch(monkeypatch, base=tmp_path)
    result = VERIFY_REPO.run(_ctx(local_path=tmp_path), None)
    assert result.ok is False
    assert result.message == LOCAL_PATH_VERIFY_REASON
    assert not calls.executed
