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
    RECORD_PATH,
    input_hash,
    read_record,
    step_hash,
    step_inputs,
    write_record,
)
from mcp_coder.utils.setup_config import DEFAULT_STEP_TIMEOUT, SetupConfig, SetupStep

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
