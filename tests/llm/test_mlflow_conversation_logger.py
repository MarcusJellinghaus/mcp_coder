"""Tests for MLflow conversation context manager (two-phase logging)."""

import json
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, call, patch

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.mlflow_conversation_logger import (
    mlflow_conversation,
    utc_timestamp,
)
from mcp_coder.llm.providers.claude.claude_mcp_guard import (
    McpServersUnavailableError,
)
from mcp_coder.llm.run_context import set_workflow
from mcp_coder.llm.types import LLMAuthError
from mcp_coder.utils.subprocess_runner import CalledProcessError


@pytest.fixture(autouse=True)
def _no_run_tags() -> Any:
    """Keep new runs free of real git calls and the build's ci.* tags."""
    with patch(
        "mcp_coder.llm.mlflow_conversation_logger._run_tags", return_value={}
    ) as mock_run_tags:
        yield mock_run_tags


class TestMlflowConversationHappyPath:
    """Test normal operation of the context manager."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_phase1_logs_prompt_phase2_logs_response(
        self, mock_get_logger: Any
    ) -> None:
        """Happy path: Phase 1 logs prompt artifact, Phase 2 logs conversation and ends FINISHED."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = False
        mock_logger.current_step.return_value = 0
        mock_get_logger.return_value = mock_logger

        response_data = {"text": "hello", "session_id": "sid-1", "provider": "claude"}

        with (
            patch(
                "mcp_coder.llm.mlflow_conversation_logger.utc_timestamp",
                side_effect=["T0", "T1"],
            ),
            mlflow_conversation(
                prompt="What is Python?",
                provider="claude",
                session_id=None,
                metadata={"model": "claude-3"},
            ) as result,
        ):
            # Verify Phase 1 happened: start_run, prompt and step params artifacts
            mock_logger.start_run.assert_called_once()
            artifact_calls = mock_logger.log_artifact.call_args_list
            assert len(artifact_calls) == 2
            assert artifact_calls[0] == call("What is Python?", "step_0_prompt.txt")
            assert artifact_calls[1][0][1] == "step_0_all_params.json"
            # Caller sets response_data
            result["response_data"] = response_data

        # Verify Phase 2: log_conversation called with prompt and response
        mock_logger.log_conversation.assert_called_once_with(
            "What is Python?",
            response_data,
            {
                "model": "claude-3",
                "workflow": None,
                "started_at": "T0",
                "ended_at": "T1",
                "status": "finished",
                "stream_file": None,
                "stream_file_url": None,
            },
        )
        mock_logger.end_run.assert_called_once_with("FINISHED", session_id="sid-1")

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_run_name_new_session(self, mock_get_logger: Any) -> None:
        """Run name includes 'new' when no existing session."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = False
        mock_logger.current_step.return_value = 0
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(prompt="hi", provider="claude") as result:
            result["response_data"] = {"text": "ok", "provider": "claude"}

        call_kwargs = mock_logger.start_run.call_args[1]
        assert "new" in call_kwargs["run_name"]


class TestMlflowConversationErrorPath:
    """Test error handling in the context manager."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_exception_during_yield_logs_error_and_ends_failed(
        self, mock_get_logger: Any
    ) -> None:
        """Exception during yield → Phase 2 logs error + ends run FAILED."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = False
        mock_logger.current_step.return_value = 0
        mock_get_logger.return_value = mock_logger

        with pytest.raises(ValueError, match="boom"):
            with mlflow_conversation(
                prompt="fail me", provider="claude", session_id="sid-x"
            ) as _result:
                raise ValueError("boom")

        mock_logger.log_error_metrics.assert_called_once()
        error_arg = mock_logger.log_error_metrics.call_args[0][0]
        assert isinstance(error_arg, ValueError)
        mock_logger.end_run.assert_called_once_with("FAILED", session_id="sid-x")


class TestMlflowConversationDisabled:
    """Test no-op behavior when MLflow is disabled or not installed."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_disabled_is_noop(self, mock_get_logger: Any) -> None:
        """When MLflow is disabled, context manager yields normally without logging."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = False
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(prompt="test", provider="claude") as result:
            assert result["response_data"] is None
            result["response_data"] = {"text": "ok"}

        mock_logger.start_run.assert_not_called()
        mock_logger.log_artifact.assert_not_called()
        mock_logger.log_conversation.assert_not_called()
        mock_logger.end_run.assert_not_called()

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_not_installed_is_noop(self, mock_get_logger: Any) -> None:
        """When MLflow not installed (_is_enabled returns False), context manager is no-op."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = False
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(prompt="test", provider="langchain") as result:
            result["response_data"] = {"text": "response"}

        mock_logger.start_run.assert_not_called()

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_disabled_yields_callable_on_stream_file(
        self, mock_get_logger: Any
    ) -> None:
        """Disabled MLflow still yields a callable no-op ``on_stream_file``."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = False
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(prompt="test", provider="claude") as result:
            assert callable(result["on_stream_file"])
            result["on_stream_file"]("/logs/x.ndjson")

        mock_logger.log_artifact.assert_not_called()


class TestMlflowConversationSessionReuse:
    """Test session reuse behavior."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_session_reuse_run_name(self, mock_get_logger: Any) -> None:
        """Passing known session_id → run_name contains 'resuming'."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = True
        mock_logger.current_step.return_value = 0
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(
            prompt="hi again", provider="claude", session_id="sid-existing"
        ) as result:
            result["response_data"] = {
                "text": "ok",
                "session_id": "sid-existing",
                "provider": "claude",
            }

        call_kwargs = mock_logger.start_run.call_args[1]
        assert "resuming" in call_kwargs["run_name"]
        assert call_kwargs["session_id"] == "sid-existing"

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_resumed_session_uses_step_1_prompt_artifact(
        self, mock_get_logger: Any
    ) -> None:
        """When resuming a session at step 1, Phase 1 artifact is step_1_prompt.txt."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = True
        mock_logger.current_step.return_value = 1
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(
            prompt="hi", provider="claude", session_id="sid-x"
        ) as result:
            result["response_data"] = {
                "text": "ok",
                "session_id": "sid-x",
                "provider": "claude",
            }

        # Phase 1 artifact should be step_1_prompt.txt
        mock_logger.log_artifact.assert_any_call("hi", "step_1_prompt.txt")


class TestMlflowConversationPhase2Failure:
    """Test that Phase 2 failures are swallowed with a warning."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_phase2_failure_logs_warning_no_exception(
        self, mock_get_logger: Any
    ) -> None:
        """If Phase 2 logging itself fails, warning is logged but no exception raised."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = False
        mock_logger.current_step.return_value = 0
        mock_logger.log_conversation.side_effect = RuntimeError("mlflow down")
        mock_get_logger.return_value = mock_logger

        with patch(
            "mcp_coder.llm.mlflow_conversation_logger.logger"
        ) as mock_module_logger:
            # Should NOT raise
            with mlflow_conversation(prompt="test", provider="claude") as result:
                result["response_data"] = {"text": "ok", "provider": "claude"}

            mock_module_logger.warning.assert_called_once()
            assert "Phase 2" in mock_module_logger.warning.call_args[0][0]


class TestMlflowConversationKilledPath:
    """Test behavior when no response and no error (process killed mid-yield)."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_no_response_no_error_ends_killed(self, mock_get_logger: Any) -> None:
        """When yield exits normally but no response_data set, end run as KILLED."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = False
        mock_logger.current_step.return_value = 0
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(
            prompt="test", provider="claude", session_id="sid-k"
        ) as _result:
            pass  # Caller never sets response_data

        mock_logger.log_conversation.assert_not_called()
        mock_logger.end_run.assert_called_once_with("KILLED", session_id="sid-k")


class TestMlflowConversationToolTrace:
    """Test tool_trace artifact logging in Phase 2."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_tool_trace_logged_as_artifact(self, mock_get_logger: Any) -> None:
        """When raw_response contains tool_trace, it is logged as tool_trace.json artifact."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = False
        mock_logger.current_step.return_value = 0
        mock_get_logger.return_value = mock_logger

        tool_trace = [
            {"name": "read_file", "args": {"path": "a.py"}, "result": "content"},
        ]
        response_data = {
            "text": "done",
            "session_id": "sid-t",
            "provider": "langchain",
            "raw_response": {"tool_trace": tool_trace, "backend": "openai"},
        }

        with mlflow_conversation(
            prompt="test", provider="langchain", session_id="sid-t"
        ) as result:
            result["response_data"] = response_data

        # prompt.txt + all_params.json (phase 1) + tool_trace.json (phase 2)
        artifact_calls = mock_logger.log_artifact.call_args_list
        assert len(artifact_calls) == 3
        assert artifact_calls[0] == call("test", "step_0_prompt.txt")
        assert artifact_calls[1][0][1] == "step_0_all_params.json"
        # Verify tool_trace.json content
        trace_content = artifact_calls[2][0][0]
        assert artifact_calls[2][0][1] == "step_0_tool_trace.json"
        assert json.loads(trace_content) == tool_trace

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_no_tool_trace_artifact_when_absent(self, mock_get_logger: Any) -> None:
        """When raw_response has no tool_trace, no extra artifact is logged."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = False
        mock_logger.current_step.return_value = 0
        mock_get_logger.return_value = mock_logger

        response_data = {
            "text": "done",
            "session_id": "sid-n",
            "provider": "claude",
            "raw_response": {"backend": "openai"},
        }

        with mlflow_conversation(
            prompt="test", provider="claude", session_id="sid-n"
        ) as result:
            result["response_data"] = response_data

        # Only the phase-1 artifacts, no tool_trace.json
        artifact_calls = mock_logger.log_artifact.call_args_list
        assert [c[0][1] for c in artifact_calls] == [
            "step_0_prompt.txt",
            "step_0_all_params.json",
        ]

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_no_tool_trace_artifact_when_empty_list(self, mock_get_logger: Any) -> None:
        """When tool_trace is an empty list, no artifact is logged."""
        mock_logger = MagicMock()
        mock_logger._is_enabled.return_value = True
        mock_logger.has_session.return_value = False
        mock_logger.current_step.return_value = 0
        mock_get_logger.return_value = mock_logger

        response_data = {
            "text": "done",
            "session_id": "sid-e",
            "provider": "langchain",
            "raw_response": {"tool_trace": [], "backend": "openai"},
        }

        with mlflow_conversation(
            prompt="test", provider="langchain", session_id="sid-e"
        ) as result:
            result["response_data"] = response_data

        # Only the phase-1 artifacts, no tool_trace.json
        artifact_calls = mock_logger.log_artifact.call_args_list
        assert [c[0][1] for c in artifact_calls] == [
            "step_0_prompt.txt",
            "step_0_all_params.json",
        ]


def _enabled_logger() -> MagicMock:
    mock_logger = MagicMock()
    mock_logger._is_enabled.return_value = True
    mock_logger.has_session.return_value = False
    mock_logger.current_step.return_value = 0
    return mock_logger


def _params_writes(mock_logger: MagicMock) -> list[dict[str, Any]]:
    """Return every parsed step_0_all_params.json write, in order."""
    return [
        json.loads(c[0][0])
        for c in mock_logger.log_artifact.call_args_list
        if c[0][1] == "step_0_all_params.json"
    ]


class TestMlflowConversationWorkflowAndStepParams:
    """Workflow fallback from the run context and the phase-1 params artifact."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_workflow_from_context_in_phase1_params(self, mock_get_logger: Any) -> None:
        """The context workflow lands in phase-1 params and phase-2 metadata."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger
        set_workflow("implement")

        with mlflow_conversation(
            prompt="go",
            provider="claude",
            metadata={"step_name": "step_1", "branch_name": "b"},
        ) as result:
            result["response_data"] = {"text": "ok", "provider": "claude"}

        params = _params_writes(mock_logger)[0]
        assert params["workflow"] == "implement"
        assert params["step_name"] == "step_1"
        assert params["branch_name"] == "b"
        assert params["provider"] == "claude"
        assert params["prompt_length"] == 2
        assert params["stream_file_url"] is None
        assert mock_logger.log_conversation.call_args[0][2]["workflow"] == "implement"

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_explicit_metadata_workflow_wins(self, mock_get_logger: Any) -> None:
        """An explicit metadata workflow is not replaced by the context value."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger
        set_workflow("implement")

        with mlflow_conversation(
            prompt="go", provider="claude", metadata={"workflow": "custom"}
        ) as result:
            result["response_data"] = {"text": "ok", "provider": "claude"}

        assert _params_writes(mock_logger)[0]["workflow"] == "custom"
        assert mock_logger.log_conversation.call_args[0][2]["workflow"] == "custom"

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_failed_step_keeps_phase1_params(self, mock_get_logger: Any) -> None:
        """A failing body still leaves workflow and step_name in phase-1 params."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger
        set_workflow("review-implementation")

        with (
            patch(
                "mcp_coder.llm.mlflow_conversation_logger.utc_timestamp",
                side_effect=["T0", "T1"],
            ),
            pytest.raises(RuntimeError, match="boom"),
        ):
            with mlflow_conversation(
                prompt="go",
                provider="claude",
                metadata={"step_name": "review_round_1"},
            ):
                raise RuntimeError("boom")

        writes = _params_writes(mock_logger)
        assert len(writes) == 2
        assert writes[0]["workflow"] == "review-implementation"
        assert writes[0]["step_name"] == "review_round_1"
        assert writes[0]["status"] is None
        assert writes[-1]["status"] == "failed"
        assert writes[-1]["ended_at"] == "T1"
        assert writes[-1]["workflow"] == "review-implementation"
        assert writes[-1]["step_name"] == "review_round_1"
        mock_logger.log_conversation.assert_not_called()

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_caller_metadata_not_mutated(self, mock_get_logger: Any) -> None:
        """The caller's metadata dict is copied, not modified."""
        mock_get_logger.return_value = _enabled_logger()
        set_workflow("implement")
        metadata: dict[str, Any] = {"step_name": "s"}

        with mlflow_conversation(
            prompt="go", provider="claude", metadata=metadata
        ) as result:
            result["response_data"] = {"text": "ok", "provider": "claude"}

        assert metadata == {"step_name": "s"}


_UTC_TIMESTAMP = "mcp_coder.llm.mlflow_conversation_logger.utc_timestamp"


class TestMlflowConversationStepTimes:
    """started_at / ended_at / status in step_N_all_params.json."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_phase1_params_have_started_at_only(self, mock_get_logger: Any) -> None:
        """The phase-1 write carries started_at; ended_at and status are null."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger

        with (
            patch(_UTC_TIMESTAMP, side_effect=["T0", "T1"]),
            mlflow_conversation(prompt="go", provider="claude") as result,
        ):
            phase1 = _params_writes(mock_logger)
            result["response_data"] = {"text": "ok", "provider": "claude"}

        assert len(phase1) == 1
        assert phase1[0]["started_at"] == "T0"
        assert phase1[0]["ended_at"] is None
        assert phase1[0]["status"] is None

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_failed_rewrite_before_error_metrics_uses_phase1_step(
        self, mock_get_logger: Any
    ) -> None:
        """The failed rewrite precedes log_error_metrics and keeps the phase-1 step."""
        mock_logger = _enabled_logger()
        mock_logger.current_step.side_effect = [0, 5]
        mock_get_logger.return_value = mock_logger

        with (
            patch(_UTC_TIMESTAMP, side_effect=["T0", "T1"]),
            pytest.raises(RuntimeError, match="boom"),
        ):
            with mlflow_conversation(prompt="go", provider="claude"):
                raise RuntimeError("boom")

        names = [
            c.args[1] if c[0] == "log_artifact" else c[0]
            for c in mock_logger.mock_calls
            if c[0] in ("log_artifact", "log_error_metrics")
        ]
        assert names == [
            "step_0_prompt.txt",
            "step_0_all_params.json",
            "step_0_all_params.json",
            "log_error_metrics",
        ]
        writes = _params_writes(mock_logger)
        assert writes[-1]["status"] == "failed"
        assert writes[-1]["started_at"] == "T0"
        assert writes[-1]["ended_at"] == "T1"

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_killed_path_rewrites_params(self, mock_get_logger: Any) -> None:
        """No response and no error: params rewritten with status killed."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger

        with (
            patch(_UTC_TIMESTAMP, side_effect=["T0", "T1"]),
            mlflow_conversation(prompt="go", provider="claude", session_id="sid-k"),
        ):
            pass

        writes = _params_writes(mock_logger)
        assert len(writes) == 2
        assert writes[-1]["status"] == "killed"
        assert writes[-1]["started_at"] == "T0"
        assert writes[-1]["ended_at"] == "T1"
        mock_logger.end_run.assert_called_once_with("KILLED", session_id="sid-k")

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_caller_started_at_wins(self, mock_get_logger: Any) -> None:
        """A started_at passed in metadata is kept; utc_timestamp runs once."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger

        with (
            patch(_UTC_TIMESTAMP, side_effect=["T1"]) as mock_ts,
            mlflow_conversation(
                prompt="go", provider="claude", metadata={"started_at": "C0"}
            ) as result,
        ):
            result["response_data"] = {"text": "ok", "provider": "claude"}

        assert mock_ts.call_count == 1
        assert _params_writes(mock_logger)[0]["started_at"] == "C0"
        logged = mock_logger.log_conversation.call_args[0][2]
        assert logged["started_at"] == "C0"
        assert logged["ended_at"] == "T1"
        assert logged["status"] == "finished"

    def test_utc_timestamp_is_aware_utc_iso(self) -> None:
        """utc_timestamp returns an ISO 8601 string with a zero UTC offset."""
        parsed = datetime.fromisoformat(utc_timestamp())

        assert parsed.utcoffset() == timedelta(0)


_BUILD_URL = "https://jenkins.example/job/Executor/7/"


class TestMlflowConversationStreamFile:
    """``stream_file`` in step params via ``on_stream_file`` and raw_response."""

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_callback_rewrites_params_while_running(self, mock_get_logger: Any) -> None:
        """The callback rewrites step_0_all_params.json before the step ends."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(prompt="go", provider="claude") as result:
            result["on_stream_file"]("/logs/s.ndjson")
            running = _params_writes(mock_logger)
            result["response_data"] = {"text": "ok", "provider": "claude"}

        assert len(running) == 2
        assert running[0]["stream_file"] is None
        assert running[1]["stream_file"] == "/logs/s.ndjson"
        assert running[1]["status"] is None

    @pytest.mark.parametrize(
        "error",
        [
            LLMTimeoutError("timed out"),
            CalledProcessError(1, ["claude"], output="", stderr="bad"),
            LLMAuthError("logged out"),
            McpServersUnavailableError(
                "boom", unavailable_servers={"mcp-tools-py": "failed"}
            ),
        ],
        ids=["timeout", "called_process", "auth", "mcp_unavailable"],
    )
    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_failed_step_keeps_stream_file_and_url(
        self,
        mock_get_logger: Any,
        error: Exception,
        tmp_path: Any,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A step failing after the callback logs stream_file and its URL."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger
        workspace = tmp_path.resolve()
        stream = workspace / "repo" / "s.ndjson"
        monkeypatch.setenv("BUILD_URL", _BUILD_URL)
        monkeypatch.setenv("WORKSPACE", str(workspace))

        with pytest.raises(type(error)):
            with mlflow_conversation(prompt="go", provider="claude") as result:
                result["on_stream_file"](str(stream))
                raise error

        final = _params_writes(mock_logger)[-1]
        assert final["status"] == "failed"
        assert final["stream_file"] == str(stream)
        assert final["stream_file_url"] == f"{_BUILD_URL}artifact/repo/s.ndjson"

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_failure_without_callback_has_null_stream_file(
        self, mock_get_logger: Any
    ) -> None:
        """A failure before the stream starts leaves stream_file null."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger

        with pytest.raises(RuntimeError, match="no cli"):
            with mlflow_conversation(prompt="go", provider="claude"):
                raise RuntimeError("no cli")

        final = _params_writes(mock_logger)[-1]
        assert final["status"] == "failed"
        assert final["stream_file"] is None
        assert final["stream_file_url"] is None

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_success_takes_stream_file_from_raw_response(
        self, mock_get_logger: Any
    ) -> None:
        """Without a callback, a finished step uses raw_response's stream_file."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(prompt="go", provider="claude") as result:
            result["response_data"] = {
                "text": "ok",
                "provider": "claude",
                "raw_response": {"stream_file": "/logs/p.ndjson"},
            }

        metadata = mock_logger.log_conversation.call_args[0][2]
        assert metadata["stream_file"] == "/logs/p.ndjson"

    @patch("mcp_coder.llm.mlflow_conversation_logger.get_mlflow_logger")
    def test_callback_write_failure_does_not_raise(self, mock_get_logger: Any) -> None:
        """A failing params write inside the callback is logged, not raised."""
        mock_logger = _enabled_logger()
        mock_get_logger.return_value = mock_logger

        with (
            patch(
                "mcp_coder.llm.mlflow_conversation_logger.logger"
            ) as mock_module_logger,
            mlflow_conversation(prompt="go", provider="claude") as result,
        ):
            mock_logger.log_artifact.side_effect = RuntimeError("mlflow down")
            result["on_stream_file"]("/logs/s.ndjson")
            mock_logger.log_artifact.side_effect = None
            result["response_data"] = {"text": "ok", "provider": "claude"}

        warnings = [c[0][0] for c in mock_module_logger.warning.call_args_list]
        assert "Recording the stream file failed" in warnings
        mock_logger.end_run.assert_called_once()
