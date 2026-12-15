"""Unit tests for the resumable rebase LLM turn in ``workflow_steps/rebase/session.py``.

``prompt_llm``, ``store_session`` and ``get_branch_name_for_logging`` are
mocked.
"""

import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.constants import LLM_INACTIVITY_TIMEOUT_SECONDS
from mcp_coder.workflow_steps.rebase.session import _prompt_in_session


def _response(text: str = "done", session_id: str | None = "sid-new") -> dict[str, Any]:
    """Minimal ``prompt_llm`` response dict."""
    return {"text": text, "session_id": session_id}


def _call_prompt_in_session(
    project_dir: Path,
    *,
    session_id: str | None = None,
    response: dict[str, Any] | None = None,
    store_side_effect: Exception | None = None,
    store_return: str = "",
) -> tuple[tuple[str, str | None], MagicMock, MagicMock]:
    """Invoke ``_prompt_in_session`` with mocks.

    Returns:
        ``(result, prompt_llm_mock, store_session_mock)``.
    """
    with (
        patch(
            "mcp_coder.workflow_steps.rebase.session.prompt_llm",
            return_value=response if response is not None else _response(),
        ) as mock_prompt,
        patch(
            "mcp_coder.workflow_steps.rebase.session.store_session",
            side_effect=store_side_effect,
            return_value=store_return,
        ) as mock_store,
        patch(
            "mcp_coder.workflow_steps.rebase.session.get_branch_name_for_logging",
            return_value="feature-branch",
        ),
    ):
        result = _prompt_in_session(
            "fix it",
            session_id,
            project_dir=project_dir,
            provider="claude",
            env_vars={"KEY": "value"},
            mcp_config="mcp.json",
            settings_file=None,
            step_name="conflict_1",
        )
    return result, mock_prompt, mock_store


class TestPromptInSession:
    """One resumable session call: prompt_llm shape + best-effort persistence."""

    def test_first_call_uses_none_session_and_inactivity_timeout(
        self, tmp_path: Path
    ) -> None:
        """First call passes session_id=None and the shared inactivity budget."""
        _, mock_prompt, _ = _call_prompt_in_session(tmp_path, session_id=None)
        kwargs = mock_prompt.call_args.kwargs
        assert kwargs["session_id"] is None
        assert kwargs["timeout"] == LLM_INACTIVITY_TIMEOUT_SECONDS
        assert kwargs["provider"] == "claude"
        assert kwargs["env_vars"] == {"KEY": "value"}
        assert kwargs["mcp_config"] == "mcp.json"
        assert kwargs["branch_name"] == "feature-branch"

    def test_bash_grants_default_none_and_forwarded(self, tmp_path: Path) -> None:
        """No grants by default; given grants reach prompt_llm unchanged."""
        _, mock_prompt, _ = _call_prompt_in_session(tmp_path)
        assert mock_prompt.call_args.kwargs["bash_grants"] is None

        with (
            patch(
                "mcp_coder.workflow_steps.rebase.session.prompt_llm",
                return_value=_response(),
            ) as granted,
            patch("mcp_coder.workflow_steps.rebase.session.store_session"),
            patch(
                "mcp_coder.workflow_steps.rebase.session.get_branch_name_for_logging",
                return_value="b",
            ),
        ):
            _prompt_in_session(
                "fix it",
                None,
                project_dir=tmp_path,
                provider="claude",
                env_vars={},
                mcp_config=None,
                settings_file=None,
                step_name="fix_1",
                bash_grants=["Bash(npm test)"],
            )
        assert granted.call_args.kwargs["bash_grants"] == ["Bash(npm test)"]

    def test_step_name_forwarded_to_prompt_llm(self, tmp_path: Path) -> None:
        """The session step name labels the prompt_llm call for MLflow."""
        _, mock_prompt, _ = _call_prompt_in_session(tmp_path)
        assert mock_prompt.call_args.kwargs["step_name"] == "conflict_1"

    def test_resume_passes_given_session_id(self, tmp_path: Path) -> None:
        """A resume threads the provided session id into prompt_llm."""
        _, mock_prompt, _ = _call_prompt_in_session(tmp_path, session_id="sid-old")
        assert mock_prompt.call_args.kwargs["session_id"] == "sid-old"

    def test_returns_text_and_new_session_id(self, tmp_path: Path) -> None:
        """The returned tuple carries the response text and new session id."""
        result, _, _ = _call_prompt_in_session(
            tmp_path, response=_response(text="resolved", session_id="sid-9")
        )
        assert result == ("resolved", "sid-9")

    def test_missing_text_returns_empty_string(self, tmp_path: Path) -> None:
        """A response without text yields "" (never None)."""
        result, _, _ = _call_prompt_in_session(
            tmp_path, response={"session_id": "sid-9"}
        )
        assert result == ("", "sid-9")

    def test_missing_session_id_keeps_the_threaded_id(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A turn that reports no session id never clears the resumed one.

        Overwriting it with None would make the next step start a fresh,
        context-free conversation instead of the rebase session.
        """
        with caplog.at_level(
            logging.WARNING, logger="mcp_coder.workflow_steps.rebase.session"
        ):
            result, _, _ = _call_prompt_in_session(
                tmp_path,
                session_id="sid-old",
                response=_response(session_id=None),
            )
        assert result == ("done", "sid-old")
        assert any("no resumable session id" in r.message for r in caplog.records)

    def test_missing_session_id_on_first_call_stays_none(self, tmp_path: Path) -> None:
        """With nothing to keep, no id is invented for the next step."""
        result, _, _ = _call_prompt_in_session(
            tmp_path, session_id=None, response=_response(session_id=None)
        )
        assert result == ("done", None)

    def test_store_session_receives_rebase_store_path(self, tmp_path: Path) -> None:
        """The exchange is persisted under .mcp-coder/rebase_sessions."""
        _, _, mock_store = _call_prompt_in_session(tmp_path)
        kwargs = mock_store.call_args.kwargs
        assert Path(kwargs["store_path"]).parts[-2:] == (
            ".mcp-coder",
            "rebase_sessions",
        )
        assert kwargs["prompt"] == "fix it"
        assert kwargs["step_name"] == "conflict_1"
        assert kwargs["branch_name"] == "feature-branch"
        assert kwargs["response_data"] == _response()

    def test_stored_session_file_logged_at_info(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The stored session file path is logged at INFO with the step name."""
        with caplog.at_level(
            logging.INFO, logger="mcp_coder.workflow_steps.rebase.session"
        ):
            _call_prompt_in_session(tmp_path, store_return="/x/session.json")
        assert any(
            r.levelno == logging.INFO
            and "/x/session.json" in r.getMessage()
            and "conflict_1" in r.getMessage()
            for r in caplog.records
        )

    def test_store_session_failure_only_warns(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A store_session failure is logged as a warning, never raised."""
        with caplog.at_level(
            logging.WARNING, logger="mcp_coder.workflow_steps.rebase.session"
        ):
            result, _, _ = _call_prompt_in_session(
                tmp_path, store_side_effect=OSError("disk full")
            )
        assert result == ("done", "sid-new")
        assert any("disk full" in record.message for record in caplog.records)
