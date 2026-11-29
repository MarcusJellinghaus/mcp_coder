"""Tests for the setup record (``mcp_coder.install.setup_state``)."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.install.setup_state import (
    CHECK_TIMEOUT,
    IGNORE_RULE,
    RECORD_NOT_IGNORED,
    RECORD_PATH,
    SetupCheckError,
    SetupCheckResult,
    check_setup,
    input_hash,
    read_record,
    step_hash,
    step_inputs,
    write_record,
)
from mcp_coder.utils.setup_config import DEFAULT_STEP_TIMEOUT, SetupConfig, SetupStep
from mcp_coder.utils.subprocess_runner import CommandResult

_MOD = "mcp_coder.install.setup_state"

_PYTHON = SetupStep(None, "python", None, DEFAULT_STEP_TIMEOUT)


def _argv(
    *argv: str,
    name: str | None = None,
    timeout: int = 60,
    inputs: tuple[str, ...] = (),
    check: tuple[str, ...] | None = None,
) -> SetupStep:
    return SetupStep(tuple(argv), None, name, timeout, inputs, check)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestStepHash:
    """``step_hash``."""

    def test_stable_for_equal_steps(self) -> None:
        first = _argv("npm", "ci", inputs=("package-lock.json",), check=("x",))
        second = _argv("npm", "ci", inputs=("package-lock.json",), check=("x",))
        assert step_hash(first, False) == step_hash(second, False)

    @pytest.mark.parametrize(
        "changed",
        [
            _argv("npm", "install"),
            _argv("npm", "ci", inputs=("package.json",)),
            _argv("npm", "ci", check=("npm", "ls")),
        ],
        ids=["argv", "inputs", "check"],
    )
    def test_differs_for_changed_definition(self, changed: SetupStep) -> None:
        assert step_hash(_argv("npm", "ci"), False) != step_hash(changed, False)

    def test_ignores_name_and_timeout(self) -> None:
        plain = _argv("npm", "ci")
        renamed = _argv("npm", "ci", name="Node", timeout=5)
        assert step_hash(plain, False) == step_hash(renamed, False)

    def test_skip_overrides_changes_python_hash(self) -> None:
        assert step_hash(_PYTHON, False) != step_hash(_PYTHON, True)

    def test_skip_overrides_ignored_for_argv_step(self) -> None:
        step = _argv("npm", "ci")
        assert step_hash(step, False) == step_hash(step, True)

    def test_builtin_differs_from_argv(self) -> None:
        assert step_hash(_PYTHON, False) != step_hash(_argv("python"), False)


class TestStepInputs:
    """``step_inputs``."""

    def test_python_builtin_has_fixed_inputs(self) -> None:
        assert step_inputs(_PYTHON) == ("pyproject.toml", "uv.lock")

    def test_argv_step_uses_declared_inputs(self) -> None:
        step = _argv("npm", "ci", inputs=("package.json", "package-lock.json"))
        assert step_inputs(step) == ("package.json", "package-lock.json")

    def test_argv_step_without_inputs(self) -> None:
        assert not step_inputs(_argv("npm", "ci"))


class TestInputHash:
    """``input_hash``."""

    def test_file_hashes_bytes(self, tmp_path: Path) -> None:
        path = tmp_path / "uv.lock"
        path.write_bytes(b"lock\r\ncontent")
        assert input_hash(path) == _sha(b"lock\r\ncontent")

    def test_missing_file_is_absent(self, tmp_path: Path) -> None:
        assert input_hash(tmp_path / "missing") == "absent"

    def test_directory_is_absent(self, tmp_path: Path) -> None:
        (tmp_path / "dir").mkdir()
        assert input_hash(tmp_path / "dir") == "absent"


@pytest.fixture
def git() -> Iterator[tuple[MagicMock, MagicMock]]:
    with (
        patch(f"{_MOD}.is_git_repository") as is_repo,
        patch(f"{_MOD}.git_check_ignore") as check_ignore,
    ):
        is_repo.return_value = True
        check_ignore.return_value = RECORD_PATH
        yield is_repo, check_ignore


_CONFIG = SetupConfig(
    (_PYTHON, _argv("npm", "ci", inputs=("package.json",))), "pyproject.toml"
)


class TestWriteRecord:
    """``write_record`` and its gitignore probe."""

    def test_round_trip(self, git: tuple[MagicMock, MagicMock], tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_bytes(b"[project]\n")
        write_record(tmp_path, _CONFIG, False)
        assert read_record(tmp_path) == [
            {
                "hash": step_hash(_PYTHON, False),
                "inputs": {"pyproject.toml": _sha(b"[project]\n"), "uv.lock": "absent"},
            },
            {
                "hash": step_hash(_CONFIG.steps[1], False),
                "inputs": {"package.json": "absent"},
            },
        ]
        _, check_ignore = git
        check_ignore.assert_called_once_with(tmp_path, pathspec=[RECORD_PATH])

    def test_file_format(
        self, git: tuple[MagicMock, MagicMock], tmp_path: Path
    ) -> None:
        write_record(tmp_path, _CONFIG, True)
        data = json.loads((tmp_path / RECORD_PATH).read_text(encoding="utf-8"))
        assert list(data) == ["steps"]
        assert data["steps"][0]["hash"] == step_hash(_PYTHON, True)

    def test_non_git_dir_writes(
        self, git: tuple[MagicMock, MagicMock], tmp_path: Path
    ) -> None:
        is_repo, check_ignore = git
        is_repo.return_value = False
        write_record(tmp_path, _CONFIG, False)
        assert (tmp_path / RECORD_PATH).is_file()
        check_ignore.assert_not_called()

    def test_not_ignored_writes_nothing(
        self,
        git: tuple[MagicMock, MagicMock],
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        _, check_ignore = git
        check_ignore.return_value = "No paths are ignored.\n"
        with caplog.at_level(logging.WARNING, logger=_MOD):
            write_record(tmp_path, _CONFIG, False)
        assert not (tmp_path / RECORD_PATH).exists()
        assert "not gitignored" in caplog.text
        assert IGNORE_RULE in caplog.text

    def test_probe_failure_writes_nothing(
        self,
        git: tuple[MagicMock, MagicMock],
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        _, check_ignore = git
        check_ignore.side_effect = RuntimeError("git broke")
        with caplog.at_level(logging.WARNING, logger=_MOD):
            write_record(tmp_path, _CONFIG, False)
        assert not (tmp_path / RECORD_PATH).exists()
        assert "git broke" in caplog.text

    def test_write_failure_logs_warning(
        self,
        git: tuple[MagicMock, MagicMock],
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        # A file where the .mcp-coder directory should be makes mkdir fail.
        (tmp_path / ".mcp-coder").write_text("", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger=_MOD):
            write_record(tmp_path, _CONFIG, False)
        assert "setup record" in caplog.text


class TestReadRecord:
    """``read_record`` returns None for anything but a well-formed record."""

    def test_missing(self, tmp_path: Path) -> None:
        assert read_record(tmp_path) is None

    @pytest.mark.parametrize(
        "content",
        [
            "{not json",
            "[]",
            "{}",
            '{"steps": {}}',
            '{"steps": [1]}',
            '{"steps": [{"hash": 1, "inputs": {}}]}',
            '{"steps": [{"hash": "h", "inputs": []}]}',
            '{"steps": [{"hash": "h"}]}',
        ],
        ids=[
            "corrupt",
            "list",
            "no-steps",
            "steps-dict",
            "step-int",
            "hash-int",
            "inputs-list",
            "no-inputs",
        ],
    )
    def test_bad_content(self, tmp_path: Path, content: str) -> None:
        path = tmp_path / RECORD_PATH
        path.parent.mkdir()
        path.write_text(content, encoding="utf-8")
        assert read_record(tmp_path) is None

    def test_empty_steps_list(self, tmp_path: Path) -> None:
        path = tmp_path / RECORD_PATH
        path.parent.mkdir()
        path.write_text('{"steps": []}', encoding="utf-8")
        assert read_record(tmp_path) == []


def _config(*steps: SetupStep) -> SetupConfig:
    return SetupConfig(tuple(steps), "pyproject.toml")


def _result(
    return_code: int = 0,
    stdout: str = "",
    stderr: str = "",
    timed_out: bool = False,
    execution_error: str | None = None,
) -> CommandResult:
    return CommandResult(return_code, stdout, stderr, timed_out, execution_error)


_CURRENT = SetupCheckResult("current")


class _Env:
    """Patched collaborators of ``check_setup``."""

    def __init__(self, run: MagicMock, resolve: MagicMock, venv: MagicMock) -> None:
        self.run = run
        self.resolve = resolve
        self.venv = venv


@pytest.fixture
def env(tmp_path: Path) -> Iterator[_Env]:
    with (
        patch(f"{_MOD}.execute_subprocess") as run,
        patch(f"{_MOD}.resolve_executable") as resolve,
        patch(f"{_MOD}.venv_python") as venv,
        patch(f"{_MOD}._ignore_problem", return_value=None),
    ):
        run.return_value = _result()
        resolve.side_effect = lambda argv0, *_a, **_k: f"/bin/{argv0}"
        venv.return_value = tmp_path / ".venv" / "python"
        yield _Env(run, resolve, venv)


class TestCheckSetupRecord:
    """``check_setup``: config without steps, record presence, step hashes."""

    def test_no_steps_is_current_without_record(
        self, env: _Env, tmp_path: Path
    ) -> None:
        assert check_setup(tmp_path, _config(), skip_overrides=False) == _CURRENT

    def test_no_record(self, env: _Env, tmp_path: Path) -> None:
        result = check_setup(tmp_path, _config(_argv("npm")), skip_overrides=False)
        assert result == SetupCheckResult("no_record")

    def test_no_record_names_missing_ignore_rule(
        self, git: tuple[MagicMock, MagicMock], tmp_path: Path
    ) -> None:
        _, check_ignore = git
        check_ignore.return_value = "No paths are ignored.\n"
        result = check_setup(tmp_path, _config(_argv("npm")), skip_overrides=False)
        assert result == SetupCheckResult("no_record", RECORD_NOT_IGNORED)

    def test_corrupt_record(self, env: _Env, tmp_path: Path) -> None:
        path = tmp_path / RECORD_PATH
        path.parent.mkdir()
        path.write_text("{not json", encoding="utf-8")
        result = check_setup(tmp_path, _config(_argv("npm")), skip_overrides=False)
        assert result.status == "no_record"

    def test_unchanged_is_current(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_PYTHON, _argv("npm", "ci"))
        write_record(tmp_path, config, False)
        assert check_setup(tmp_path, config, skip_overrides=False) == _CURRENT

    @pytest.mark.parametrize(
        ("recorded", "current"),
        [
            ((_argv("npm", "ci"),), (_argv("npm", "ci"), _argv("make"))),
            ((_argv("make"), _argv("npm", "ci")), (_argv("make"),)),
            ((_argv("npm", "ci"),), (_argv("npm", "install"),)),
        ],
        ids=["added", "removed", "changed"],
    )
    def test_steps_changed(
        self,
        env: _Env,
        tmp_path: Path,
        recorded: tuple[SetupStep, ...],
        current: tuple[SetupStep, ...],
    ) -> None:
        write_record(tmp_path, _config(*recorded), False)
        result = check_setup(tmp_path, _config(*current), skip_overrides=False)
        assert result == SetupCheckResult("outdated", "setup steps changed")

    def test_skip_overrides_differs(self, env: _Env, tmp_path: Path) -> None:
        write_record(tmp_path, _config(_PYTHON), False)
        result = check_setup(tmp_path, _config(_PYTHON), skip_overrides=True)
        assert result.reason == "setup steps changed"

    def test_renamed_or_new_timeout_is_current(self, env: _Env, tmp_path: Path) -> None:
        write_record(tmp_path, _config(_argv("npm", "ci")), False)
        config = _config(_argv("npm", "ci", name="Node", timeout=5))
        assert check_setup(tmp_path, config, skip_overrides=False) == _CURRENT


class TestCheckSetupEnvironment:
    """``check_setup``: the venv interpreter of a ``python`` step."""

    def test_python_step_without_venv(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_PYTHON)
        write_record(tmp_path, config, False)
        env.venv.return_value = None
        result = check_setup(tmp_path, config, skip_overrides=False)
        assert result == SetupCheckResult("outdated", "environment missing")
        env.venv.assert_called_once_with(tmp_path / ".venv")

    def test_checked_before_inputs(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_PYTHON)
        write_record(tmp_path, config, False)
        (tmp_path / "uv.lock").write_bytes(b"new")
        env.venv.return_value = None
        result = check_setup(tmp_path, config, skip_overrides=False)
        assert result.reason == "environment missing"

    def test_no_python_step_ignores_venv(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci"))
        write_record(tmp_path, config, False)
        env.venv.return_value = None
        assert check_setup(tmp_path, config, skip_overrides=False) == _CURRENT
        env.venv.assert_not_called()


class TestCheckSetupInputs:
    """``check_setup``: input file hashes."""

    def test_changed_input(self, env: _Env, tmp_path: Path) -> None:
        (tmp_path / "uv.lock").write_bytes(b"old")
        config = _config(_PYTHON)
        write_record(tmp_path, config, False)
        (tmp_path / "uv.lock").write_bytes(b"new")
        result = check_setup(tmp_path, config, skip_overrides=False)
        assert result == SetupCheckResult("outdated", "uv.lock changed")

    def test_input_created(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci", inputs=("package-lock.json",)))
        write_record(tmp_path, config, False)
        (tmp_path / "package-lock.json").write_bytes(b"{}")
        result = check_setup(tmp_path, config, skip_overrides=False)
        assert result.reason == "package-lock.json changed"

    def test_input_deleted(self, env: _Env, tmp_path: Path) -> None:
        (tmp_path / "package-lock.json").write_bytes(b"{}")
        config = _config(_argv("npm", "ci", inputs=("package-lock.json",)))
        write_record(tmp_path, config, False)
        (tmp_path / "package-lock.json").unlink()
        result = check_setup(tmp_path, config, skip_overrides=False)
        assert result.reason == "package-lock.json changed"

    def test_first_mismatch_wins(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_PYTHON, _argv("npm", "ci", inputs=("package.json",)))
        write_record(tmp_path, config, False)
        (tmp_path / "package.json").write_bytes(b"{}")
        (tmp_path / "uv.lock").write_bytes(b"new")
        (tmp_path / "pyproject.toml").write_bytes(b"new")
        result = check_setup(tmp_path, config, skip_overrides=False)
        assert result.reason == "pyproject.toml changed"

    def test_changed_input_stops_before_check(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci", inputs=("a",), check=("npm", "ls")))
        write_record(tmp_path, config, False)
        (tmp_path / "a").write_bytes(b"x")
        result = check_setup(tmp_path, config, skip_overrides=False)
        assert result.reason == "a changed"
        env.run.assert_not_called()


class TestCheckSetupCommand:
    """``check_setup``: the ``check`` commands."""

    def test_failing_check(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci", name="Node", check=("npm", "ls")))
        write_record(tmp_path, config, False)
        env.run.return_value = _result(1, "missing foo\n", "npm ERR!\n")
        result = check_setup(tmp_path, config, skip_overrides=False)
        assert result == SetupCheckResult(
            "outdated", "Node check failed", "missing foo\nnpm ERR!"
        )

    def test_passing_check(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci", check=("npm", "ls")))
        write_record(tmp_path, config, False)
        assert check_setup(tmp_path, config, skip_overrides=False) == _CURRENT
        args, options = env.run.call_args.args
        assert args == ["/bin/npm", "ls"]
        assert options.capture_output is True
        assert options.timeout_seconds == CHECK_TIMEOUT
        assert options.cwd == str(tmp_path)

    def test_inputs_and_check_both_evaluated(self, env: _Env, tmp_path: Path) -> None:
        (tmp_path / "a").write_bytes(b"x")
        config = _config(_argv("npm", "ci", inputs=("a",), check=("npm", "ls")))
        write_record(tmp_path, config, False)
        assert check_setup(tmp_path, config, skip_overrides=False) == _CURRENT
        env.run.assert_called_once()

    def test_neither_declared(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci"))
        write_record(tmp_path, config, False)
        assert check_setup(tmp_path, config, skip_overrides=False) == _CURRENT
        env.run.assert_not_called()

    def test_overlay_only_after_python(self, env: _Env, tmp_path: Path) -> None:
        config = _config(
            _argv("a", check=("before",)), _PYTHON, _argv("b", check=("after",))
        )
        write_record(tmp_path, config, False)
        assert check_setup(tmp_path, config, skip_overrides=False) == _CURRENT
        before, after = env.run.call_args_list
        assert before.args[1].env is None
        assert after.args[1].env["VIRTUAL_ENV"] == str(tmp_path / ".venv")
        assert env.resolve.call_args_list[0].kwargs["path"] is None
        assert (
            env.resolve.call_args_list[1].kwargs["path"] == (after.args[1].env["PATH"])
        )

    def test_check_not_found(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci", name="Node", check=("npm", "ls")))
        write_record(tmp_path, config, False)
        env.resolve.side_effect = None
        env.resolve.return_value = None
        with pytest.raises(SetupCheckError, match="Node: check 'npm' not found") as exc:
            check_setup(tmp_path, config, skip_overrides=False)
        assert exc.value.timed_out is False

    def test_check_timeout(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci", name="Node", check=("npm", "ls")))
        write_record(tmp_path, config, False)
        env.run.return_value = _result(-1, timed_out=True)
        with pytest.raises(SetupCheckError, match="timed out after 60s") as exc:
            check_setup(tmp_path, config, skip_overrides=False)
        assert exc.value.timed_out is True

    def test_check_execution_error(self, env: _Env, tmp_path: Path) -> None:
        config = _config(_argv("npm", "ci", name="Node", check=("npm", "ls")))
        write_record(tmp_path, config, False)
        env.run.return_value = _result(-1, execution_error="cannot start")
        with pytest.raises(SetupCheckError, match="Node: check cannot start") as exc:
            check_setup(tmp_path, config, skip_overrides=False)
        assert exc.value.timed_out is False
