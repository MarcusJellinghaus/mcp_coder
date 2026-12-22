"""Tests for mcp_coder.llm.providers.langchain.__init__."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestAskLangchain:
    """Tests for ask_langchain function."""

    def _make_config(self, backend: str = "openai") -> dict[str, str | None]:
        return {
            "provider": "langchain",
            "backend": backend,
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }

    def _mock_chat_model(self, text: str = "Hello!") -> MagicMock:
        mock_model = MagicMock()
        mock_ai_msg = MagicMock()
        mock_ai_msg.content = text
        mock_ai_msg.model_dump.return_value = {"type": "ai", "content": text}
        mock_model.invoke.return_value = mock_ai_msg
        return mock_model

    def test_returns_llm_response_dict(self) -> None:
        """ask_langchain returns a complete LLMResponseDict."""
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=self._make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.load_langchain_history",
                return_value=[],
            ),
            patch("mcp_coder.llm.providers.langchain._text.store_langchain_history"),
            patch(
                "mcp_coder.llm.providers.langchain._text._create_chat_model",
                return_value=self._mock_chat_model("Hello!"),
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("Hi")
        assert result["text"] == "Hello!"
        assert result["provider"] == "langchain"
        assert result["session_id"] is not None

    def test_generates_session_id_when_none_given(self) -> None:
        """A UUID session_id is generated when none is provided."""
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=self._make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.load_langchain_history",
                return_value=[],
            ),
            patch("mcp_coder.llm.providers.langchain._text.store_langchain_history"),
            patch(
                "mcp_coder.llm.providers.langchain._text._create_chat_model",
                return_value=self._mock_chat_model("ok"),
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("question")
        # Must be a valid UUID
        uuid.UUID(str(result["session_id"]))

    def test_preserves_provided_session_id(
        self, skip_langchain_history_guard: None
    ) -> None:
        """When session_id is passed, it is preserved in the response."""
        sid = "my-session-123"
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=self._make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.load_langchain_history",
                return_value=[],
            ),
            patch("mcp_coder.llm.providers.langchain._text.store_langchain_history"),
            patch(
                "mcp_coder.llm.providers.langchain._text._create_chat_model",
                return_value=self._mock_chat_model("ok"),
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("question", session_id=sid)
        assert result["session_id"] == sid

    def test_raises_value_error_for_unknown_backend(self) -> None:
        """Unsupported backend raises ValueError with a clear message."""
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value={**self._make_config(), "backend": "unknown_llm"},
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.load_langchain_history",
                return_value=[],
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(ValueError, match="unknown_llm"):
                ask_langchain("question")

    def test_raises_value_error_when_backend_not_configured(self) -> None:
        """Missing backend config raises ValueError."""
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value={**self._make_config(), "backend": None},
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.load_langchain_history",
                return_value=[],
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(ValueError, match="backend"):
                ask_langchain("question")

    def test_stream_raises_on_first_next_when_backend_not_configured(self) -> None:
        """ask_langchain_stream raises the same error, lazily, on the first next()."""
        with patch(
            "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
            return_value={**self._make_config(), "backend": None},
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            gen = ask_langchain_stream("question")
            with pytest.raises(
                ValueError, match="llm.langchain.backend not configured"
            ):
                next(gen)

    def test_history_is_updated_and_stored(
        self, skip_langchain_history_guard: None
    ) -> None:
        """After a call, history is stored in messages_from_dict format."""
        store_mock = MagicMock()
        # Provide prior history in the new serialized format
        prior_history = [
            {"type": "human", "data": {"content": "prev"}},
        ]
        with (
            patch(
                "mcp_coder.llm.providers.langchain._entry._load_langchain_config",
                return_value=self._make_config(),
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.load_langchain_history",
                return_value=prior_history,
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text.store_langchain_history",
                store_mock,
            ),
            patch(
                "mcp_coder.llm.providers.langchain._text._create_chat_model",
                return_value=self._mock_chat_model("answer"),
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            ask_langchain("new question", session_id="sid")
        stored_messages = store_mock.call_args[0][1]  # second positional arg
        # All entries should use {"type": ..., "data": {...}} format
        types = [m["type"] for m in stored_messages]
        assert types == ["human", "human", "ai"]
        contents = [m["data"]["content"] for m in stored_messages]
        assert contents == ["prev", "new question", "answer"]


class TestCreateChatModel:
    """Tests for _create_chat_model() dispatcher."""

    def test_dispatches_to_openai_backend(self) -> None:
        """Config with backend=openai calls create_openai_model."""
        mock_model = MagicMock()
        with patch(
            "mcp_coder.llm.providers.langchain.openai_backend.create_openai_model",
            return_value=mock_model,
        ) as mock_create:
            from mcp_coder.llm.providers.langchain._setup import _create_chat_model

            result = _create_chat_model(
                {"backend": "openai", "model": "gpt-4o", "api_key": "k"}
            )
        assert result is mock_model
        mock_create.assert_called_once_with(
            model="gpt-4o", api_key="k", base_url=None, api_version=None, timeout=30
        )

    def test_dispatches_to_gemini_backend(self) -> None:
        """Config with backend=gemini calls create_gemini_model."""
        mock_model = MagicMock()
        with patch(
            "mcp_coder.llm.providers.langchain.gemini_backend.create_gemini_model",
            return_value=mock_model,
        ) as mock_create:
            from mcp_coder.llm.providers.langchain._setup import _create_chat_model

            result = _create_chat_model(
                {"backend": "gemini", "model": "gemini-2.0-flash", "api_key": "k"}
            )
        assert result is mock_model
        mock_create.assert_called_once_with(
            model="gemini-2.0-flash", api_key="k", timeout=30
        )

    def test_dispatches_to_anthropic_backend(self) -> None:
        """Config with backend=anthropic calls create_anthropic_model."""
        mock_model = MagicMock()
        with patch(
            "mcp_coder.llm.providers.langchain.anthropic_backend.create_anthropic_model",
            return_value=mock_model,
        ) as mock_create:
            from mcp_coder.llm.providers.langchain._setup import _create_chat_model

            result = _create_chat_model(
                {
                    "backend": "anthropic",
                    "model": "claude-sonnet-4-20250514",
                    "api_key": "k",
                }
            )
        assert result is mock_model
        mock_create.assert_called_once_with(
            model="claude-sonnet-4-20250514", api_key="k", timeout=30
        )

    def test_dispatches_to_ollama_backend(self) -> None:
        """Config with backend=ollama calls create_ollama_model."""
        mock_model = MagicMock()
        with patch(
            "mcp_coder.llm.providers.langchain.ollama_backend.create_ollama_model",
            return_value=mock_model,
        ) as mock_create:
            from mcp_coder.llm.providers.langchain._setup import _create_chat_model

            result = _create_chat_model(
                {
                    "backend": "ollama",
                    "model": "llama3.1",
                    "api_key": "k",
                    "base_url": "http://localhost:11434",
                }
            )
        assert result is mock_model
        mock_create.assert_called_once_with(
            model="llama3.1",
            api_key="k",
            base_url="http://localhost:11434",
            timeout=30,
        )

    def test_raises_on_unknown_backend(self) -> None:
        """Unknown backend raises ValueError."""
        from mcp_coder.llm.providers.langchain._setup import _create_chat_model

        with pytest.raises(ValueError, match="unknown_llm"):
            _create_chat_model({"backend": "unknown_llm", "model": "x"})


# ---------------------------------------------------------------------------
# Fake exception classes for testing error tuple patching
# ---------------------------------------------------------------------------


class _FakeAuthError(Exception):
    """Fake auth error for testing exception tuple patching."""


class _FakeClientError(Exception):
    """Fake Google ClientError for testing."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


_MOD = "mcp_coder.llm.providers.langchain"

#: Names *consumed* by the moved setup helpers resolve through ``_setup``'s
#: globals, so patching them on the package would silently no-op.
_SETUP = f"{_MOD}._setup"
_TEXT = f"{_MOD}._text"
_AGENT_MODE = f"{_MOD}._agent_mode"
_ENTRY = f"{_MOD}._entry"


# ---------------------------------------------------------------------------
# _ask_text connection/auth error tests
# ---------------------------------------------------------------------------


class TestAskTextConnectionError:
    """_ask_text wraps connection errors as LLMConnectionError."""

    def _make_config(self, backend: str = "openai") -> dict[str, str | None]:
        return {
            "provider": "langchain",
            "backend": backend,
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }

    def test_connection_error_raises_llm_connection_error(self) -> None:
        """OSError from chat_model.invoke() raises LLMConnectionError."""
        from mcp_coder.llm.providers.langchain._exceptions import LLMConnectionError

        mock_model = MagicMock()
        mock_model.invoke.side_effect = ConnectionError("Connection reset by peer")
        with (
            patch(
                f"{_ENTRY}._load_langchain_config",
                return_value=self._make_config(),
            ),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(LLMConnectionError):
                ask_langchain("question")

    def test_connection_error_message_contains_provider_hint(self) -> None:
        """LLMConnectionError message contains provider name and env var hint."""
        from mcp_coder.llm.providers.langchain._exceptions import LLMConnectionError

        mock_model = MagicMock()
        mock_model.invoke.side_effect = ConnectionError("Connection reset")
        with (
            patch(
                f"{_ENTRY}._load_langchain_config",
                return_value=self._make_config("openai"),
            ),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(LLMConnectionError, match="OPENAI_API_KEY") as exc_info:
                ask_langchain("question")
        assert "OpenAI" in str(exc_info.value)


class TestAskTextAuthError:
    """_ask_text wraps auth errors as LLMAuthError."""

    def _make_config(self, backend: str = "openai") -> dict[str, str | None]:
        return {
            "provider": "langchain",
            "backend": backend,
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }

    def test_auth_error_raises_llm_auth_error(self) -> None:
        """Auth error from chat_model.invoke() raises LLMAuthError."""
        from mcp_coder.llm.providers.langchain._exceptions import LLMAuthError

        mock_model = MagicMock()
        mock_model.invoke.side_effect = _FakeAuthError("invalid key")
        with (
            patch(
                f"{_ENTRY}._load_langchain_config",
                return_value=self._make_config("openai"),
            ),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
            patch(f"{_SETUP}.openai_auth_errors", return_value=(_FakeAuthError,)),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(LLMAuthError):
                ask_langchain("question")

    def test_auth_error_message_contains_provider_hint(self) -> None:
        """LLMAuthError message contains provider name and env var hint."""
        from mcp_coder.llm.providers.langchain._exceptions import LLMAuthError

        mock_model = MagicMock()
        mock_model.invoke.side_effect = _FakeAuthError("invalid key")
        with (
            patch(
                f"{_ENTRY}._load_langchain_config",
                return_value=self._make_config("openai"),
            ),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
            patch(f"{_SETUP}.openai_auth_errors", return_value=(_FakeAuthError,)),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(LLMAuthError, match="OPENAI_API_KEY") as exc_info:
                ask_langchain("question")
        assert "OpenAI" in str(exc_info.value)


class TestAskTextBlockContent:
    """_ask_text returns plain text when the model answers with content blocks."""

    def test_block_content_returns_plain_text(self) -> None:
        """Text and raw response hold the text; history keeps the native blocks."""
        blocks = [{"type": "text", "text": "Hi"}]
        mock_model = MagicMock()
        mock_ai_msg = MagicMock()
        mock_ai_msg.content = blocks
        mock_ai_msg.model_dump.return_value = {"type": "ai", "content": blocks}
        mock_model.invoke.return_value = mock_ai_msg
        store_mock = MagicMock()
        config: dict[str, str | None] = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=config),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history", store_mock),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            result = ask_langchain("question")

        assert result["text"] == "Hi"
        assert result["raw_response"]["response_content"] == "Hi"
        stored = store_mock.call_args[0][1]
        assert stored[-1]["type"] == "ai"
        assert stored[-1]["data"]["content"] == blocks


# ---------------------------------------------------------------------------
# _ask_agent connection/auth error tests
# ---------------------------------------------------------------------------


class TestAskAgentConnectionError:
    """_ask_agent wraps connection errors as LLMConnectionError."""

    def _make_config(self, backend: str = "openai") -> dict[str, str | None]:
        return {
            "provider": "langchain",
            "backend": backend,
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }

    def test_connection_error_raises_llm_connection_error(self) -> None:
        """ConnectionError from asyncio.run(run_agent(...)) raises LLMConnectionError."""
        from mcp_coder.llm.providers.langchain._exceptions import LLMConnectionError

        with (
            patch(
                f"{_ENTRY}._load_langchain_config",
                return_value=self._make_config(),
            ),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD}.agent.run_agent",
                new_callable=AsyncMock,
                side_effect=ConnectionError("Connection refused"),
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(LLMConnectionError):
                ask_langchain("question", mcp_config="/tmp/mcp.json")

    def test_non_connection_error_propagates(self) -> None:
        """Non-connection errors propagate unchanged from agent path."""
        with (
            patch(
                f"{_ENTRY}._load_langchain_config",
                return_value=self._make_config(),
            ),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD}.agent.run_agent",
                new_callable=AsyncMock,
                side_effect=RuntimeError("unexpected agent error"),
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(RuntimeError, match="unexpected agent error"):
                ask_langchain("question", mcp_config="/tmp/mcp.json")


class TestAskAgentAuthError:
    """_ask_agent wraps auth errors as LLMAuthError."""

    def _make_config(self, backend: str = "openai") -> dict[str, str | None]:
        return {
            "provider": "langchain",
            "backend": backend,
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }

    def test_auth_error_raises_llm_auth_error(self) -> None:
        """Auth error from agent run raises LLMAuthError."""
        from mcp_coder.llm.providers.langchain._exceptions import LLMAuthError

        with (
            patch(
                f"{_ENTRY}._load_langchain_config",
                return_value=self._make_config("openai"),
            ),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD}.agent.run_agent",
                new_callable=AsyncMock,
                side_effect=_FakeAuthError("invalid key"),
            ),
            patch(f"{_SETUP}.openai_auth_errors", return_value=(_FakeAuthError,)),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain

            with pytest.raises(LLMAuthError):
                ask_langchain("question", mcp_config="/tmp/mcp.json")
