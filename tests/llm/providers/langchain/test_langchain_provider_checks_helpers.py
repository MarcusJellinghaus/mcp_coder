"""Tests for the ``_provider_checks`` helpers behind verify_langchain().

Kept apart from ``test_langchain_provider_checks.py``, whose autouse
``_clear_env`` fixture empties ``os.environ`` for every test in that module.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from mcp_coder.llm.providers.langchain._provider_checks import (
    _check_model_listed,
    _check_package_installed,
    _mask_api_key,
)


class TestMaskApiKey:
    """Focused tests for _mask_api_key helper."""

    def test_normal_key(self) -> None:
        assert _mask_api_key("sk-abcd1234wxyz5678") == "sk-a...5678, len=19"

    def test_short_key(self) -> None:
        assert _mask_api_key("short") == "<malformed>, len=5"

    def test_15_chars_reveals_nothing(self) -> None:
        assert _mask_api_key("123456789012345") == "<malformed>, len=15"

    def test_16_chars(self) -> None:
        assert _mask_api_key("1234567890123456") == "1234...3456, len=16"

    def test_none(self) -> None:
        assert _mask_api_key(None) is None

    def test_empty_string(self) -> None:
        assert _mask_api_key("") is None


class TestCheckPackageInstalled:
    """Tests for _check_package_installed helper."""

    def test_installed_package(self) -> None:
        assert _check_package_installed("os") is True

    def test_not_installed_package(self) -> None:
        assert _check_package_installed("nonexistent_package_xyz_123") is False


class TestListModelsForBackendErrors:
    """Tests for _list_models_for_backend error handling with specific exceptions."""

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_connection_error_returns_error_type_connection(
        self, mock_list: MagicMock
    ) -> None:
        from mcp_coder.llm.providers.langchain._exceptions import LLMConnectionError
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        mock_list.side_effect = LLMConnectionError("Connection to OpenAI API failed")
        result = _list_models_for_backend("openai", "sk-test", None)
        assert result["ok"] is False
        assert result["error_type"] == "connection"

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_auth_error_returns_error_type_auth(self, mock_list: MagicMock) -> None:
        from mcp_coder.llm.providers.langchain._exceptions import LLMAuthError
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        mock_list.side_effect = LLMAuthError("Authentication to OpenAI API failed")
        result = _list_models_for_backend("openai", "sk-test", None)
        assert result["ok"] is False
        assert result["error_type"] == "auth"

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_unknown_error_returns_error_type_unknown(
        self, mock_list: MagicMock
    ) -> None:
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        mock_list.side_effect = RuntimeError("something broke")
        result = _list_models_for_backend("openai", "sk-test", None)
        assert result["ok"] is False
        assert result["error_type"] == "unknown"

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_connection_error_message_preserved(self, mock_list: MagicMock) -> None:
        from mcp_coder.llm.providers.langchain._exceptions import LLMConnectionError
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        hint_msg = (
            "Connection to OpenAI API failed: some error\n"
            "Check:\n"
            "  1. OPENAI_API_KEY env var or api_key in config.toml"
        )
        mock_list.side_effect = LLMConnectionError(hint_msg)
        result = _list_models_for_backend("openai", "sk-test", None)
        assert result["error"] == hint_msg

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_auth_error_message_preserved(self, mock_list: MagicMock) -> None:
        from mcp_coder.llm.providers.langchain._exceptions import LLMAuthError
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        hint_msg = (
            "Authentication to OpenAI API failed: invalid key\n"
            "Check:\n"
            "  1. OPENAI_API_KEY env var is set and valid"
        )
        mock_list.side_effect = LLMAuthError(hint_msg)
        result = _list_models_for_backend("openai", "sk-test", None)
        assert result["error"] == hint_msg

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_success_has_no_error_type(self, mock_list: MagicMock) -> None:
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        mock_list.return_value = ["gpt-4o", "gpt-3.5-turbo"]
        result = _list_models_for_backend("openai", "sk-test", None)
        assert result["ok"] is True
        assert "error_type" not in result

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_404_with_base_url_returns_error_type_base_url(
        self, mock_list: MagicMock
    ) -> None:
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        mock_list.side_effect = Exception("Error code: 404 - {'detail': 'Not Found'}")
        result = _list_models_for_backend("openai", None, "https://h/v1/completions")
        assert result["ok"] is False
        assert result["error_type"] == "base_url"
        assert "base URL" in result["error"]
        assert "/chat/completions" in result["error"]

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_404_without_base_url_stays_unknown(self, mock_list: MagicMock) -> None:
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        mock_list.side_effect = Exception("Error code: 404 - {'detail': 'Not Found'}")
        result = _list_models_for_backend("openai", None, None)
        assert result["ok"] is False
        assert result["error_type"] == "unknown"
        assert "base URL" not in result["error"]

    @patch("mcp_coder.llm.providers.langchain._models.list_openai_models")
    def test_non_404_error_with_base_url_stays_unknown(
        self, mock_list: MagicMock
    ) -> None:
        from mcp_coder.llm.providers.langchain._provider_checks import (
            _list_models_for_backend,
        )

        mock_list.side_effect = Exception("boom")
        result = _list_models_for_backend("openai", None, "https://h/v1/completions")
        assert result["ok"] is False
        assert result["error_type"] == "unknown"


class TestCheckModelListed:
    """Step 11 — cross-check the configured model against a model listing.

    The check is advisory: ``ok`` is ``True`` or ``None``, never ``False``.
    A relay that will not serve ``/models`` says nothing about whether the
    config is right, and a genuinely wrong model still fails the live test
    prompt, which already sets exit 1.
    """

    def test_model_present_in_listing(self) -> None:
        entry = _check_model_listed(
            "Qwen-2.5-72B", {"ok": True, "value": ["Qwen-2.5-72B", "gpt-4o"]}
        )
        assert entry["ok"] is True
        assert entry["value"] == "Qwen-2.5-72B found on server"

    def test_near_miss_is_suggested(self) -> None:
        entry = _check_model_listed(
            "Qwen-2.5-72b", {"ok": True, "value": ["Qwen-2.5-72B", "gpt-4o"]}
        )
        assert entry["ok"] is None
        assert "Qwen-2.5-72b not offered by the server (2 models listed)" in str(
            entry["value"]
        )
        assert "did you mean Qwen-2.5-72B?" in str(entry["value"])

    def test_no_near_miss_omits_suggestion(self) -> None:
        entry = _check_model_listed(
            "llama3.1", {"ok": True, "value": ["gpt-4o", "text-embedding-3-small"]}
        )
        assert entry["ok"] is None
        assert "llama3.1 not offered by the server (2 models listed)" in str(
            entry["value"]
        )
        assert "did you mean" not in str(entry["value"])

    def test_auth_failure_degrades_to_could_not_verify(self) -> None:
        entry = _check_model_listed(
            "gpt-4o",
            {
                "ok": False,
                "value": [],
                "error": "401 Unauthorized",
                "error_type": "auth",
            },
        )
        assert entry["ok"] is None
        assert entry["value"] == "could not verify (server does not expose /models)"

    def test_404_listing_degrades_to_could_not_verify(self) -> None:
        entry = _check_model_listed(
            "gpt-4o",
            {"ok": False, "value": [], "error": "404 Not Found", "error_type": "404"},
        )
        assert entry["ok"] is None
        assert entry["value"] == "could not verify (server does not expose /models)"

    def test_no_model_configured(self) -> None:
        entry = _check_model_listed(None, {"ok": True, "value": ["gpt-4o"]})
        assert entry["ok"] is None
        assert entry["value"] == "no model configured"

    def test_missing_value_key_counts_as_empty_listing(self) -> None:
        entry = _check_model_listed("gpt-4o", {"ok": True})
        assert entry["ok"] is None
        assert "0 models listed" in str(entry["value"])

    def test_never_reports_false(self) -> None:
        """No input shape may produce ok=False — that would move overall_ok."""
        listings: list[dict[str, object]] = [
            {"ok": True, "value": ["gpt-4o"]},
            {"ok": True, "value": []},
            {"ok": False, "value": []},
            {},
        ]
        for listing in listings:
            for model in ("gpt-4o", "nope", None):
                assert _check_model_listed(model, listing)["ok"] is not False
