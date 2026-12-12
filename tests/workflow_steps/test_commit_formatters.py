"""Tests for the workflow_steps run_formatters step."""

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.toolkit import ActionResult, VerifyItem
from mcp_coder.workflow_steps.commit import (
    FormatterConfigError,
    check_formatter_config,
    run_formatters,
)

LEGACY_WARNING = "[tool.mcp-coder.implement] format_code is ignored"
VERIFY_TOOLKIT = "mcp_coder.workflow_steps.commit.verify_toolkit"
INVALID_TOOLKIT = "[tool.mcp-coder.toolkit]\nbogus = 1\n"


def _write_pyproject(project_dir: Path, content: str) -> None:
    (project_dir / "pyproject.toml").write_text(content, encoding="utf-8")


def _raise_value_error(*_args: object) -> list[VerifyItem]:
    raise ValueError("No formatter declared")


def _ok(request: str = "format@apply") -> list[tuple[str, ActionResult]]:
    return [(request, ActionResult(status="ok", summary=""))]


class TestRunFormattersGate:
    """Test the format_code gate and config errors in run_formatters."""

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_disabled_skips_formatting(
        self, mock_run_binding: MagicMock, tmp_path: Path
    ) -> None:
        """format_code = false → run_binding not called, True."""
        _write_pyproject(tmp_path, "[tool.mcp-coder]\nformat_code = false\n")

        assert run_formatters(tmp_path) is True
        mock_run_binding.assert_not_called()

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_key_absent_runs_formatting(
        self, mock_run_binding: MagicMock, tmp_path: Path
    ) -> None:
        """Key absent → run_binding called once with the commit entry."""
        mock_run_binding.return_value = _ok()

        assert run_formatters(tmp_path) is True
        mock_run_binding.assert_called_once()
        assert mock_run_binding.call_args.args[1:] == (tmp_path, "commit")

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_load_error_raises_config_error(
        self,
        mock_run_binding: MagicMock,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """load_toolkit ValueError → FormatterConfigError with its message."""
        monkeypatch.setattr(
            "mcp_coder.workflow_steps.commit.load_toolkit", _raise_value_error
        )

        with pytest.raises(FormatterConfigError, match="No formatter declared") as exc:
            run_formatters(tmp_path)
        assert isinstance(exc.value.__cause__, ValueError)
        mock_run_binding.assert_not_called()

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_error_result_returns_false(
        self,
        mock_run_binding: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """An error result from run_binding → False and logged, no exception."""
        mock_run_binding.return_value = [
            (
                "format@apply",
                ActionResult(status="error", summary="No formatter declared"),
            )
        ]

        assert run_formatters(tmp_path) is False
        assert "No formatter declared" in caplog.text

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_non_bool_format_code_raises_config_error(
        self, mock_run_binding: MagicMock, tmp_path: Path
    ) -> None:
        """Non-bool format_code → FormatterConfigError."""
        _write_pyproject(tmp_path, '[tool.mcp-coder]\nformat_code = "false"\n')

        with pytest.raises(FormatterConfigError, match="format_code"):
            run_formatters(tmp_path)
        mock_run_binding.assert_not_called()

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_empty_commit_binding_skips_formatting(
        self, mock_run_binding: MagicMock, tmp_path: Path
    ) -> None:
        """An empty commit binding → True, run_binding not called."""
        _write_pyproject(tmp_path, "[tool.mcp-coder.toolkit.bindings]\ncommit = []\n")

        assert run_formatters(tmp_path) is True
        mock_run_binding.assert_not_called()

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_broken_toolkit_config_raises_when_disabled(
        self, mock_run_binding: MagicMock, tmp_path: Path
    ) -> None:
        """Invalid toolkit config with format_code = false → FormatterConfigError."""
        _write_pyproject(
            tmp_path, f"[tool.mcp-coder]\nformat_code = false\n\n{INVALID_TOOLKIT}"
        )

        with pytest.raises(FormatterConfigError, match="bogus"):
            run_formatters(tmp_path)
        mock_run_binding.assert_not_called()


class TestCheckFormatterConfig:
    """Test check_formatter_config helper."""

    def test_disabled_returns_none_without_verify(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """format_code = false → None, verify_toolkit not called."""
        _write_pyproject(tmp_path, "[tool.mcp-coder]\nformat_code = false\n")
        monkeypatch.setattr(VERIFY_TOOLKIT, _raise_value_error)

        assert check_formatter_config(tmp_path) is None

    def test_clean_verify_returns_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Verify with only ok items → None."""
        monkeypatch.setattr(
            VERIFY_TOOLKIT, lambda _l, _p, _a: [VerifyItem("formatter", "ok")]
        )

        assert check_formatter_config(tmp_path) is None

    def test_verify_error_item_returns_message(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A verify error item → message naming it and its detail."""
        monkeypatch.setattr(
            VERIFY_TOOLKIT,
            lambda _l, _p, _a: [
                VerifyItem("formatter", "error", "No formatter declared")
            ],
        )

        message = check_formatter_config(tmp_path)

        assert message is not None
        assert "formatter" in message
        assert "No formatter declared" in message

    def test_verify_raising_returns_message(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """verify_toolkit ValueError → its message."""
        monkeypatch.setattr(VERIFY_TOOLKIT, _raise_value_error)

        assert check_formatter_config(tmp_path) == "No formatter declared"

    def test_invalid_toolkit_config_when_disabled_returns_message(
        self, tmp_path: Path
    ) -> None:
        """Invalid toolkit config with format_code = false → message."""
        _write_pyproject(
            tmp_path, f"[tool.mcp-coder]\nformat_code = false\n\n{INVALID_TOOLKIT}"
        )

        message = check_formatter_config(tmp_path)

        assert message is not None
        assert "bogus" in message

    def test_non_bool_format_code_returns_message(self, tmp_path: Path) -> None:
        """Non-bool format_code → error message naming the key."""
        _write_pyproject(tmp_path, '[tool.mcp-coder]\nformat_code = "false"\n')

        message = check_formatter_config(tmp_path)

        assert message is not None
        assert "format_code" in message

    def test_legacy_warning_only_when_requested(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Legacy key warning is logged only with warn_legacy_key=True."""
        _write_pyproject(tmp_path, "[tool.mcp-coder.implement]\nformat_code = true\n")

        with caplog.at_level(logging.WARNING):
            check_formatter_config(tmp_path)
        assert LEGACY_WARNING not in caplog.text

        with caplog.at_level(logging.WARNING):
            check_formatter_config(tmp_path, warn_legacy_key=True)
        assert LEGACY_WARNING in caplog.text

    def test_legacy_warning_when_formatting_disabled(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Legacy key warning is logged even when format_code = false."""
        _write_pyproject(
            tmp_path,
            "[tool.mcp-coder]\nformat_code = false\n\n"
            "[tool.mcp-coder.implement]\nformat_code = true\n",
        )

        with caplog.at_level(logging.WARNING):
            assert check_formatter_config(tmp_path, warn_legacy_key=True) is None
        assert LEGACY_WARNING in caplog.text

    @pytest.mark.parametrize(
        ("content", "fragment"),
        [
            pytest.param("tool = 1\n", "'tool'", id="tool_int"),
            pytest.param("[tool]\nmcp-coder = 1\n", "'mcp-coder'", id="mcp_coder_int"),
            pytest.param("[tool.mcp-coder]\nimplement = 1\n", None, id="implement_int"),
            pytest.param(
                '[tool.mcp-coder]\nimplement = "format_code"\n',
                None,
                id="implement_str",
            ),
            pytest.param(
                '[tool.mcp-coder]\nimplement = ["format_code"]\n',
                None,
                id="implement_list",
            ),
        ],
    )
    def test_non_table_shape_does_not_crash(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        content: str,
        fragment: str | None,
    ) -> None:
        """A non-table tool / mcp-coder gives a message; implement is ignored."""
        _write_pyproject(tmp_path, content)

        with caplog.at_level(logging.WARNING):
            message = check_formatter_config(tmp_path, warn_legacy_key=True)

        if fragment is None:
            assert message is None
        else:
            assert message is not None
            assert fragment in message
        assert LEGACY_WARNING not in caplog.text


class TestRunFormatters:
    """Test run_formatters function."""

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_run_formatters_success(self, mock_run_binding: MagicMock) -> None:
        """Test running formatters successfully."""
        mock_run_binding.return_value = _ok()

        result = run_formatters(Path("/test/project"))

        assert result is True
        mock_run_binding.assert_called_once()

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_run_formatters_skipped_counts_as_success(
        self, mock_run_binding: MagicMock
    ) -> None:
        """A skipped result is not a failure."""
        mock_run_binding.return_value = [
            ("format@apply", ActionResult(status="skipped", summary="nothing to do"))
        ]

        assert run_formatters(Path("/test/project")) is True

    @patch("mcp_coder.workflow_steps.commit.run_binding")
    def test_run_formatters_failure(self, mock_run_binding: MagicMock) -> None:
        """Test running formatters with failure."""
        mock_run_binding.return_value = [
            ("format@apply", ActionResult(status="error", summary="Black failed"))
        ]

        result = run_formatters(Path("/test/project"))

        assert result is False
