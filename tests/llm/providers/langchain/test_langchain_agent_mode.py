"""Tests for agent mode routing and MLflow logging in langchain provider."""

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_config(backend: str = "openai") -> dict[str, str | None]:
    """Build a minimal langchain config dict for testing."""
    return {
        "provider": "langchain",
        "backend": backend,
        "model": "gpt-4o",
        "api_key": None,
        "base_url": None,
        "api_version": None,
    }


class TestAskLangchainAgentMode:
    """Tests for agent mode routing in ask_langchain()."""

    def test_routes_to_agent_when_mcp_config_provided(self) -> None:
        """When mcp_config is set, run_agent is called."""
        mock_run_agent = AsyncMock(
            return_value=(
                "agent answer",
                [{"type": "human", "content": "q"}],
                {"agent_steps": 1, "total_tool_calls": 0, "tool_trace": []},
                "sid",
            )
        )
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=_make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent._check_agent_dependencies",
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent.run_agent",
                mock_run_agent,
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode._create_chat_model",
                return_value=MagicMock(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode.load_langchain_history",
                return_value=[],
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("question", mcp_config="/path/to/.mcp.json")
        assert result["text"] == "agent answer"
        mock_run_agent.assert_called_once()

    def test_omits_session_id_when_turn_stored_no_history(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """A turn that persisted nothing reports no resumable session id.

        ``run_agent`` relays the done event's verdict (``None`` here); the
        provider passes it straight through rather than second-guessing it.
        create_plan / review / rebase chain ``result["session_id"]`` into the
        next prompt_llm call, so handing back an id with no history file would
        abort that turn with the resume guard's ValueError.
        """
        monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))
        mock_run_agent = AsyncMock(
            return_value=("agent answer", [], {"usage": {}}, None)
        )
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=_make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent._check_agent_dependencies",
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent.run_agent",
                mock_run_agent,
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode._create_chat_model",
                return_value=MagicMock(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode.load_langchain_history",
                return_value=[],
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("question", mcp_config="/path/to/.mcp.json")

        assert result["text"] == "agent answer"
        assert not list(tmp_path.rglob("*.json"))
        assert result["session_id"] is None

    def test_routes_to_text_mode_when_mcp_config_none(self) -> None:
        """When mcp_config is None, _create_chat_model dispatch used."""
        mock_model = MagicMock()
        mock_ai_msg = MagicMock()
        mock_ai_msg.content = "text answer"
        mock_model.invoke.return_value = mock_ai_msg
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=_make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.load_langchain_history",
                return_value=[],
            ),
            patch("mcp_coder.llm.providers.langchain._text.store_langchain_history"),
            patch(
                "mcp_coder.llm.providers.langchain._text._create_chat_model",
                return_value=mock_model,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("question", mcp_config=None)
        assert result["text"] == "text answer"

    def test_raises_import_error_when_deps_missing(self) -> None:
        """Agent mode raises ImportError if langchain-mcp-adapters not installed."""
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=_make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent._check_agent_dependencies",
                side_effect=ImportError("langchain-mcp-adapters"),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode.load_langchain_history",
                return_value=[],
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(ImportError, match="langchain-mcp-adapters"):
                ask_langchain("question", mcp_config="/path/to/.mcp.json")

    def test_agent_mode_does_not_store_history(
        self, skip_langchain_history_guard: None
    ) -> None:
        """Agent mode never stores: run_agent_stream is the single storage site.

        ``_ask_agent`` dropped its ``store_langchain_history`` call, so storing
        here again would double-write the same turn. What *is* stored is
        asserted by the ``run_agent_stream`` tests.
        """
        serialized_messages: list[dict[str, Any]] = [
            {"type": "human", "content": "question"},
            {"type": "ai", "content": "", "tool_calls": [{"name": "read_file"}]},
            {"type": "tool", "name": "read_file", "content": "file data"},
            {"type": "ai", "content": "Here is the answer"},
        ]
        mock_run_agent = AsyncMock(
            return_value=(
                "Here is the answer",
                serialized_messages,
                {"agent_steps": 1, "total_tool_calls": 1, "tool_trace": []},
                "sid",
            )
        )
        store_mock = MagicMock()
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=_make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent._check_agent_dependencies",
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent.run_agent",
                mock_run_agent,
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode._create_chat_model",
                return_value=MagicMock(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode.load_langchain_history",
                return_value=[],
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode.store_langchain_history",
                store_mock,
                create=True,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain(
                "question", session_id="sid", mcp_config="/path/.mcp.json"
            )
        store_mock.assert_not_called()
        # The history still reaches the caller via raw_response.
        assert result["raw_response"]["messages"] == serialized_messages

    def test_agent_mode_populates_raw_response(self) -> None:
        """raw_response contains messages, backend, model, agent stats."""
        stats = {
            "agent_steps": 2,
            "total_tool_calls": 3,
            "tool_trace": [{"name": "t", "args": {}, "result": "r"}],
        }
        mock_run_agent = AsyncMock(
            return_value=("answer", [{"type": "ai", "content": "answer"}], stats, "sid")
        )
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=_make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent._check_agent_dependencies",
            ),
            patch(
                "mcp_coder.llm.providers.langchain.agent.run_agent",
                mock_run_agent,
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode._create_chat_model",
                return_value=MagicMock(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._agent_mode.load_langchain_history",
                return_value=[],
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("question", mcp_config="/path/.mcp.json")
        raw = result["raw_response"]
        assert raw["backend"] == "openai"
        assert raw["model"] == "gpt-4o"
        assert raw["agent_steps"] == 2
        assert raw["total_tool_calls"] == 3
        tool_trace = raw["tool_trace"]
        assert isinstance(tool_trace, list)
        assert len(tool_trace) == 1
        assert "messages" in raw

    def test_backward_compatible_text_only(self) -> None:
        """Existing text-only call still works (regression check)."""
        mock_model = MagicMock()
        mock_ai_msg = MagicMock()
        mock_ai_msg.content = "gemini reply"
        mock_model.invoke.return_value = mock_ai_msg
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=_make_config("gemini"),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.load_langchain_history",
                return_value=[],
            ),
            patch("mcp_coder.llm.providers.langchain._text.store_langchain_history"),
            patch(
                "mcp_coder.llm.providers.langchain._text._create_chat_model",
                return_value=mock_model,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("Hi", timeout=10)
        assert result["text"] == "gemini reply"
        assert result["provider"] == "langchain"
