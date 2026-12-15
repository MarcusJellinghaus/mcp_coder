"""Tests for ``WorkflowAbort`` and the ``run_guarded`` abort branch."""

import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort, run_guarded
from mcp_coder.workflow_utils.phase_log import log_phase
from tests.logged_out_capture import AUTH_MESSAGE

PROJECT_DIR = Path("/fake/project")


@pytest.fixture(autouse=True)
def _stub_branch_head() -> Iterator[None]:
    """Keep the comment builder away from real git."""
    with patch(
        "mcp_coder.workflow_utils.failure_handling._branch_head",
        return_value=("feat", "abc1234"),
    ):
        yield


def _run(body: object, **overrides: object) -> int:
    """Invoke run_guarded with sensible defaults for the guard metadata."""
    kwargs: dict[str, object] = {
        "project_dir": PROJECT_DIR,
        "from_label_id": "busy",
        "general_category": "general_failed",
        "workflow_title": "Test Workflow",
    }
    kwargs.update(overrides)
    return run_guarded(body, **kwargs)  # type: ignore[arg-type]


def _abort() -> WorkflowAbort:
    return WorkflowAbort("timeout", "Prompt 1 (timeout)", "took too long")


class TestWorkflowAbortType:
    """WorkflowAbort escapes ``except Exception`` and stores its data."""

    def test_is_base_exception_not_exception(self) -> None:
        assert issubclass(WorkflowAbort, BaseException)
        assert not issubclass(WorkflowAbort, Exception)

    def test_except_exception_does_not_catch_it(self) -> None:
        with pytest.raises(WorkflowAbort):
            try:
                raise _abort()
            except Exception:  # pylint: disable=broad-exception-caught
                pytest.fail("except Exception caught a WorkflowAbort")

    def test_attributes_and_str(self) -> None:
        abort = WorkflowAbort("auth", "Prompt 2 (auth)", "log in", next_step="Run x")

        assert abort.reason == "auth"
        assert abort.stage == "Prompt 2 (auth)"
        assert abort.message == "log in"
        assert abort.next_step == "Run x"
        assert str(abort) == "log in"

    def test_next_step_defaults_to_none(self) -> None:
        assert _abort().next_step is None

    def test_fields_default_to_empty(self) -> None:
        assert _abort().fields == ()
        abort = WorkflowAbort.from_llm_error(LLMTimeoutError("t"), "P ({reason})")
        assert abort.fields == ()

    def test_fields_stored(self) -> None:
        abort = WorkflowAbort("r", "s", "m", fields=(("Verdict", "x"),))

        assert abort.fields == (("Verdict", "x"),)


class TestFromLlmError:
    """``from_llm_error`` classifies the LLM exception and fills the stage."""

    def test_timeout(self) -> None:
        abort = WorkflowAbort.from_llm_error(
            LLMTimeoutError("t"), "Prompt 1 ({reason})"
        )

        assert abort.reason == "timeout"
        assert abort.stage == "Prompt 1 (timeout)"
        assert abort.message == "t"
        assert abort.next_step is None

    def test_mcp_unavailable_names_servers(self) -> None:
        exc = McpServersUnavailableError(
            "boom", unavailable_servers={"mcp-tools-py": "failed"}
        )

        abort = WorkflowAbort.from_llm_error(exc, "Prompt 1 ({reason})")

        assert abort.reason == "mcp_unavailable"
        assert abort.stage == "Prompt 1 (mcp_unavailable)"
        assert "mcp-tools-py" in abort.message

    def test_auth(self) -> None:
        exc = LLMAuthError(AUTH_MESSAGE)

        abort = WorkflowAbort.from_llm_error(exc, "Prompt 1 ({reason})")

        assert abort.reason == "auth"
        assert abort.message == str(exc)

    def test_other_exception_is_general(self) -> None:
        abort = WorkflowAbort.from_llm_error(
            RuntimeError("boom"), "Prompt 3 ({reason})"
        )

        assert abort.reason == "general"
        assert abort.stage == "Prompt 3 (general)"
        assert abort.message == "boom"

    def test_explicit_message_wins(self) -> None:
        abort = WorkflowAbort.from_llm_error(
            LLMTimeoutError("t"), "Prompt 1 ({reason})", message="x"
        )

        assert abort.message == "x"


class TestLogPhase:
    """A WorkflowAbort passes through ``log_phase`` unchanged."""

    def test_propagates_same_object(self) -> None:
        abort = _abort()

        with pytest.raises(WorkflowAbort) as excinfo:
            with log_phase("p"):
                raise abort

        assert excinfo.value is abort


class TestRunGuardedAbort:
    """The ``except WorkflowAbort`` branch of ``run_guarded``."""

    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    def test_without_hook_takes_crash_path(self, mock_handle: MagicMock) -> None:
        def body() -> int:
            raise _abort()

        result = _run(body)

        assert result == 1
        mock_handle.assert_called_once()
        failure = mock_handle.call_args.args[0]
        comment = mock_handle.call_args.args[1]
        assert failure.category == "general_failed"
        assert comment.startswith("## ❌ Test Workflow Crashed")

    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    def test_hook_receives_abort(self, mock_handle: MagicMock) -> None:
        abort = _abort()
        hook = MagicMock()

        def body() -> int:
            raise abort

        result = _run(body, on_abort=hook)

        assert result == 1
        hook.assert_called_once_with(abort)
        mock_handle.assert_not_called()

    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    def test_failing_hook_is_logged(
        self, mock_handle: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        def hook(_abort: WorkflowAbort) -> None:
            raise RuntimeError("hook broke")

        def body() -> int:
            raise _abort()

        with caplog.at_level(
            logging.ERROR, logger="mcp_coder.workflow_utils.failure_handling"
        ):
            result = _run(body, on_abort=hook)

        assert result == 1
        mock_handle.assert_not_called()
        assert any(
            r.levelno == logging.ERROR
            and "Safety net failure handling also failed" in r.getMessage()
            for r in caplog.records
        )
