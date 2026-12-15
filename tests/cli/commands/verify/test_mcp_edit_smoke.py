"""Tests for the _run_mcp_edit_smoke_test function in mcp_edit_smoke."""

import functools
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.verify.mcp_edit_smoke import _run_mcp_edit_smoke_test
from mcp_coder.utils.verify_render import STATUS_SYMBOLS, Row

from .conftest import fake_probes, run_verify


def _minimal_llm_response() -> dict[str, Any]:
    """Return a minimal LLMResponseDict-shaped dict for mocking prompt_llm."""
    return {
        "version": "1.0",
        "timestamp": "2026-01-01T00:00:00",
        "text": "OK",
        "session_id": None,
        "provider": "claude",
        "raw_response": {},
    }


def _claude_ok() -> dict[str, Any]:
    return {
        "cli_found": {"ok": True, "value": "YES"},
        "cli_works": {"ok": True, "value": "YES"},
        "api_integration": {"ok": True, "value": "OK", "error": None},
        "overall_ok": True,
    }


def _langchain_ok() -> dict[str, Any]:
    return {
        "backend": {"ok": True, "value": "openai"},
        "model": {"ok": True, "value": "gpt-4"},
        "api_key": {"ok": True, "value": "sk-ab...7x2f", "source": "env var"},
        "langchain_core": {"ok": True, "value": "installed"},
        "backend_package": {"ok": True, "value": "langchain-openai installed"},
        "overall_ok": True,
    }


def _mlflow_not_installed() -> dict[str, Any]:
    return {
        "installed": {"ok": False, "value": "not installed"},
        "overall_ok": True,
    }


def _mcp_ok() -> dict[str, Any]:
    return {
        "servers": {
            "mcp-tools-py": {"ok": True, "value": "5 tools available", "tools": 5},
        },
        "overall_ok": True,
    }


class TestMcpEditSmokeTest:
    """Tests for _run_mcp_edit_smoke_test function."""

    @pytest.fixture
    def mock_prompt_llm(self) -> MagicMock:
        """The ``prompt_llm`` the direct-call tests pass in."""
        return MagicMock()

    def _symbols(self) -> dict[str, str]:
        return {"success": "[OK]", "failure": "[FAIL]", "warning": "[WARN]"}

    def test_smoke_test_pass_displays_ok(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Smoke test passes when prompt_llm writes B between A and C."""
        test_file = tmp_path / ".scratch" / "mcp_coder_verify.md"

        def fake_llm(*args: Any, **kwargs: Any) -> dict[str, Any]:
            test_file.write_text("A\nB\nC\n", encoding="utf-8")
            return {"text": "done"}

        mock_prompt_llm.side_effect = fake_llm

        result = _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert result.marker == "[OK]"
        assert "edit verified" in result.value

    def test_smoke_test_prompt_uses_posix_scratch_path(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Prompt names the test file with forward slashes."""
        mock_prompt_llm.return_value = {"text": "done"}

        _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        prompt = mock_prompt_llm.call_args.args[0]
        assert ".scratch/mcp_coder_verify.md" in prompt

    def test_smoke_test_keeps_existing_scratch_dir(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """An existing .scratch/ and its other files survive the run."""
        scratch_dir = tmp_path / ".scratch"
        scratch_dir.mkdir()
        other = scratch_dir / "other.txt"
        other.write_text("keep", encoding="utf-8")
        mock_prompt_llm.return_value = {"text": "done"}

        _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert scratch_dir.exists()
        assert other.exists()
        assert not (scratch_dir / "mcp_coder_verify.md").exists()

    def test_smoke_test_removes_scratch_dir_it_created(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A .scratch/ created by the smoke test is removed afterwards."""
        mock_prompt_llm.return_value = {"text": "done"}

        _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert not (tmp_path / ".scratch").exists()

    def test_smoke_test_keeps_created_scratch_dir_when_not_empty(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Files added to a freshly created .scratch/ during the run survive."""
        scratch_dir = tmp_path / ".scratch"
        test_file = scratch_dir / "mcp_coder_verify.md"
        agent_file = scratch_dir / "agent.txt"

        def fake_llm(*args: Any, **kwargs: Any) -> dict[str, Any]:
            agent_file.write_text("agent", encoding="utf-8")
            test_file.write_text("A\nB\nC\n", encoding="utf-8")
            return {"text": "done"}

        mock_prompt_llm.side_effect = fake_llm

        result = _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert "edit verified" in result.value
        assert agent_file.exists()
        assert not test_file.exists()

    def test_smoke_test_skipped_when_scratch_gitignored_without_rule(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Skipped, creating nothing, when .scratch/ is gitignored and no rule exposes it."""
        (tmp_path / ".gitignore").write_text(".scratch/\n", encoding="utf-8")

        result = _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert result.marker == "[WARN]"
        assert "skipped: .scratch/mcp_coder_verify.md not exposed" in result.value
        mock_prompt_llm.assert_not_called()
        assert not (tmp_path / ".scratch").exists()

    def test_smoke_test_runs_when_scratch_gitignored_with_rule(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A read-write rule keeps the smoke test running with .scratch/ gitignored."""
        (tmp_path / ".gitignore").write_text(".scratch/\n", encoding="utf-8")
        (tmp_path / ".mcp-file-access").write_text(
            "read-write /.scratch/\n", encoding="utf-8"
        )
        test_file = tmp_path / ".scratch" / "mcp_coder_verify.md"

        def fake_llm(*args: Any, **kwargs: Any) -> dict[str, Any]:
            test_file.write_text("A\nB\nC\n", encoding="utf-8")
            return {"text": "done"}

        mock_prompt_llm.side_effect = fake_llm

        result = _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        mock_prompt_llm.assert_called_once()
        assert result.marker == "[OK]"
        assert not (tmp_path / ".scratch").exists()

    def test_smoke_test_skipped_when_read_only_rule(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A read-only rule on .scratch/ skips the smoke test."""
        (tmp_path / ".mcp-file-access").write_text(
            "read-only /.scratch/\n", encoding="utf-8"
        )

        result = _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert result.marker == "[WARN]"
        assert "read-only rule" in result.value
        mock_prompt_llm.assert_not_called()
        assert not (tmp_path / ".scratch").exists()

    def test_smoke_test_skipped_when_rules_file_invalid(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """An invalid rules file skips the smoke test and points to PROJECT."""
        (tmp_path / ".mcp-file-access").write_text(
            "writable /.scratch/\n", encoding="utf-8"
        )

        result = _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert result.marker == "[WARN]"
        assert result.value == "skipped: invalid .mcp-file-access (see FILE ACCESS)"
        mock_prompt_llm.assert_not_called()

    def test_smoke_test_fail_displays_warning(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Smoke test warns when prompt_llm does not edit the file."""
        mock_prompt_llm.return_value = {"text": "done"}

        result = _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert result.marker == "[WARN]"
        assert "edit not verified" in result.value

    def test_smoke_test_error_displays_warning(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Smoke test warns when prompt_llm raises an exception."""
        mock_prompt_llm.side_effect = TimeoutError("timed out")

        result = _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert result.marker == "[WARN]"
        assert "edit not verified" in result.value
        assert "timed out" in result.value

    def test_smoke_test_does_not_affect_exit_code(self, tmp_path: Path) -> None:
        """Smoke test failure does not affect exit code."""
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(json.dumps({"mcpServers": {"srv": {}}}), encoding="utf-8")
        probes = fake_probes(
            resolve_llm_method=MagicMock(return_value=("langchain", "config.toml")),
            verify_claude=MagicMock(return_value=_claude_ok()),
            verify_langchain=MagicMock(return_value=_langchain_ok()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            verify_mcp_servers=MagicMock(return_value=_mcp_ok()),
            verify_config=MagicMock(return_value={"entries": [], "has_error": False}),
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
            # The test prompt answers OK; the smoke test's LLM does not edit the file.
            prompt_llm=MagicMock(return_value=_minimal_llm_response()),
            mcp_edit_smoke=functools.partial(
                _run_mcp_edit_smoke_test,
                prompt_llm=MagicMock(return_value={"text": "done"}),
            ),
        )

        exit_code = run_verify(
            probes, mcp_config=".mcp.json", project_dir=str(tmp_path)
        )

        assert exit_code == 0

    def test_smoke_test_gitignore_check_error_displays_warning(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """An error from the access check becomes a warning row.

        mcp-workspace catches every read error of the rule files itself, so
        the error is raised from its access decision.
        """
        with patch(
            "mcp_workspace.file_tools.file_access._access",
            side_effect=OSError("gitignore unreadable"),
        ):
            result = _run_mcp_edit_smoke_test(
                tmp_path,
                "langchain",
                "/fake/.mcp.json",
                self._symbols(),
                prompt_llm=mock_prompt_llm,
            )

        assert result.marker == "[WARN]"
        assert "edit not verified (gitignore unreadable)" in result.value
        mock_prompt_llm.assert_not_called()
        assert not (tmp_path / ".scratch").exists()

    def test_gitignore_check_error_does_not_stop_verify(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """verify completes and shows the smoke test row when the check raises.

        The smoke test turns the access-check error into this row
        (``test_smoke_test_gitignore_check_error_displays_warning``).
        """
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(json.dumps({"mcpServers": {"srv": {}}}), encoding="utf-8")
        smoke_row = Row(
            "MCP edit smoke test",
            STATUS_SYMBOLS["warning"],
            "edit not verified (gitignore unreadable)",
        )
        probes = fake_probes(
            resolve_llm_method=MagicMock(return_value=("langchain", "config.toml")),
            verify_claude=MagicMock(return_value=_claude_ok()),
            verify_langchain=MagicMock(return_value=_langchain_ok()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            verify_mcp_servers=MagicMock(return_value=_mcp_ok()),
            verify_config=MagicMock(return_value={"entries": [], "has_error": False}),
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
            prompt_llm=MagicMock(return_value=_minimal_llm_response()),
            mcp_edit_smoke=MagicMock(return_value=smoke_row),
        )

        exit_code = run_verify(
            probes, mcp_config=".mcp.json", project_dir=str(tmp_path)
        )
        output = capsys.readouterr().out

        assert exit_code == 0
        assert "MCP edit smoke test" in output
        assert "edit not verified (gitignore unreadable)" in output

    def test_smoke_test_cleans_up_file(
        self,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test file is cleaned up after smoke test."""
        mock_prompt_llm.return_value = {"text": "done"}

        _run_mcp_edit_smoke_test(
            tmp_path,
            "langchain",
            "/fake/.mcp.json",
            self._symbols(),
            prompt_llm=mock_prompt_llm,
        )

        assert not (tmp_path / ".scratch" / "mcp_coder_verify.md").exists()

    def test_smoke_test_skipped_when_no_mcp_config(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Smoke test line not in output when no mcp_config."""
        smoke = MagicMock(
            return_value=Row(
                "MCP edit smoke test", STATUS_SYMBOLS["success"], "edit verified"
            )
        )
        probes = fake_probes(
            resolve_llm_method=MagicMock(return_value=("langchain", "config.toml")),
            verify_claude=MagicMock(return_value=_claude_ok()),
            verify_langchain=MagicMock(return_value=_langchain_ok()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            verify_config=MagicMock(return_value={"entries": [], "has_error": False}),
            resolve_mcp_config_path=MagicMock(return_value=None),
            prompt_llm=MagicMock(return_value=_minimal_llm_response()),
            mcp_edit_smoke=smoke,
        )

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "MCP edit smoke test" not in output
        smoke.assert_not_called()
