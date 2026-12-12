"""Tests for verify_langchain() domain function."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from mcp_coder.llm.providers.langchain.verification import (
    _check_mcp_adapter_packages,
    verify_langchain,
)

_PROVIDER_CHECKS = "mcp_coder.llm.providers.langchain._provider_checks"


class TestVerifyLangchain:
    """Tests for verify_langchain() domain function."""

    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_no_backend_configured(self, mock_config: MagicMock) -> None:
        mock_config.return_value = {
            "provider": "langchain",
            "backend": None,
            "model": None,
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["backend"]["ok"] is False
        assert result["overall_ok"] is False

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_openai_backend_configured(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": "sk-abcd1234wxyz5678",
            "base_url": None,
            "api_version": None,
        }
        mock_pkg.return_value = True
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["backend"]["ok"] is True
        assert result["backend"]["value"] == "openai"
        assert result["model"]["value"] == "gpt-4o"

    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_api_key_masking_in_result(self, mock_config: MagicMock) -> None:
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": "sk-abcd1234wxyz5678",
            "base_url": None,
            "api_version": None,
        }
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["api_key"]["value"] == "sk-a...5678, len=19"
        assert result["api_key"]["source"] == "config.toml"

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_no_api_key_fails_the_contract(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        """No prompt is sent, but a required-and-missing api_key still fails.

        verify_langchain stopped sending a test prompt long ago; since step 9
        the per-backend contract supplies the verdict instead, so an openai
        config with no credential anywhere is exit-1 with a named cause.
        """
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        mock_pkg.return_value = True
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert "test_prompt" not in result
        assert result["overall_ok"] is False
        assert "OPENAI_API_KEY" in result["api_key"]["value"]

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_langchain_core_not_installed(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        # langchain_core missing, backend_package ok, mcp_adapters ok, langgraph ok
        mock_pkg.side_effect = [False, True, True, True]
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["langchain_core"]["ok"] is False
        assert result["langchain_core"]["value"] == "not installed"

    @patch(f"{_PROVIDER_CHECKS}._list_models_for_backend")
    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_check_models_flag(
        self,
        mock_config: MagicMock,
        mock_pkg: MagicMock,
        mock_list: MagicMock,
    ) -> None:
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": "sk-test1234test5678",
            "base_url": None,
            "api_version": None,
        }
        mock_pkg.return_value = True
        mock_list.return_value = {"ok": True, "value": ["gpt-4o", "gpt-3.5-turbo"]}
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain(check_models=True)
        assert "available_models" in result
        assert result["available_models"]["ok"] is True

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_check_models_not_present_by_default(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        mock_pkg.return_value = True
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert "available_models" not in result

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_backend_package_not_installed(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        # langchain_core ok, backend_package missing, mcp_adapters ok, langgraph ok
        mock_pkg.side_effect = [True, False, True, True]
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["backend_package"]["ok"] is False
        assert result["overall_ok"] is False

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_api_key_from_env_var(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        mock_pkg.return_value = True
        with patch.dict("os.environ", {"OPENAI_API_KEY": "sk-from-env-12345678"}):
            result = verify_langchain()
        assert result["api_key"]["ok"] is True
        assert result["api_key"]["source"] == "OPENAI_API_KEY env var"
        assert result["api_key"]["value"] == "sk-f...5678, len=20"


class TestCheckMcpAdapterPackages:
    """Tests for _check_mcp_adapter_packages helper."""

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    def test_both_installed(self, mock_pkg: MagicMock) -> None:
        mock_pkg.return_value = True
        result = _check_mcp_adapter_packages()
        assert result["mcp_adapters"]["ok"] is True
        assert "installed" in result["mcp_adapters"]["value"]
        assert result["langgraph"]["ok"] is True
        assert "installed" in result["langgraph"]["value"]

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    def test_mcp_adapters_missing(self, mock_pkg: MagicMock) -> None:
        # langchain_mcp_adapters missing, langgraph installed
        mock_pkg.side_effect = [False, True]
        result = _check_mcp_adapter_packages()
        assert result["mcp_adapters"]["ok"] is False
        assert "not installed" in result["mcp_adapters"]["value"]
        assert result["langgraph"]["ok"] is True

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    def test_langgraph_missing(self, mock_pkg: MagicMock) -> None:
        # langchain_mcp_adapters installed, langgraph missing
        mock_pkg.side_effect = [True, False]
        result = _check_mcp_adapter_packages()
        assert result["mcp_adapters"]["ok"] is True
        assert result["langgraph"]["ok"] is False
        assert "not installed" in result["langgraph"]["value"]


class TestVerifyLangchainMcpSection:
    """Tests for MCP-related sections in verify_langchain()."""

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_includes_mcp_adapter_check(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        """verify_langchain() result includes mcp_adapters entry."""
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        mock_pkg.return_value = True
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert "mcp_adapters" in result
        assert "langgraph" in result
        assert result["mcp_adapters"]["ok"] is True
        assert result["langgraph"]["ok"] is True

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_mcp_adapters_missing_fails_overall(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        """overall_ok is False when MCP adapter packages are missing."""
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        # langchain_core ok, backend_package ok, mcp_adapters fail, langgraph ok
        mock_pkg.side_effect = [True, True, False, True]
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["mcp_adapters"]["ok"] is False
        assert result["overall_ok"] is False


class TestInstallHints:
    """Tests for install_hint fields in verification results."""

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_langchain_core_missing_has_install_hint(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        """When langchain-core is not installed, result includes install_hint."""
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        # langchain_core missing, backend_package ok, mcp_adapters ok, langgraph ok
        mock_pkg.side_effect = [False, True, True, True]
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["langchain_core"]["ok"] is False
        assert (
            result["langchain_core"]["install_hint"]
            == 'pip install "mcp-coder[langchain-openai]"'
        )

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_langchain_core_hint_falls_back_to_base_for_unknown_backend(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        """An unknown backend gets the base extra in the langchain-core hint."""
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "opnai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        # langchain_core missing, mcp_adapters ok, langgraph ok (no backend package)
        mock_pkg.side_effect = [False, True, True]
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["langchain_core"]["ok"] is False
        assert (
            result["langchain_core"]["install_hint"]
            == 'pip install "mcp-coder[langchain-base]"'
        )

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_backend_package_missing_has_install_hint(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        """When backend package is missing, result includes install_hint with correct pip name."""
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        # langchain_core ok, backend_package missing, mcp_adapters ok, langgraph ok
        mock_pkg.side_effect = [True, False, True, True]
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["backend_package"]["ok"] is False
        assert (
            result["backend_package"]["install_hint"]
            == 'pip install "mcp-coder[langchain-openai]"'
        )

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    def test_mcp_adapters_missing_has_install_hint(self, mock_pkg: MagicMock) -> None:
        """When langchain-mcp-adapters is missing, result includes install_hint."""
        # mcp_adapters missing, langgraph ok
        mock_pkg.side_effect = [False, True]
        result = _check_mcp_adapter_packages()
        assert result["mcp_adapters"]["ok"] is False
        assert (
            result["mcp_adapters"]["install_hint"]
            == 'pip install "mcp-coder[langchain-base]"'
        )

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    def test_langgraph_missing_has_install_hint(self, mock_pkg: MagicMock) -> None:
        """When langgraph is missing, result includes install_hint."""
        # mcp_adapters ok, langgraph missing
        mock_pkg.side_effect = [True, False]
        result = _check_mcp_adapter_packages()
        assert result["langgraph"]["ok"] is False
        assert (
            result["langgraph"]["install_hint"]
            == 'pip install "mcp-coder[langchain-base]"'
        )

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_installed_packages_have_no_install_hint(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        """When packages are installed, no install_hint key is present."""
        mock_config.return_value = {
            "provider": "langchain",
            "backend": "openai",
            "model": "gpt-4o",
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        mock_pkg.return_value = True
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert "install_hint" not in result["langchain_core"]
        assert "install_hint" not in result["backend_package"]
        assert "install_hint" not in result["mcp_adapters"]
        assert "install_hint" not in result["langgraph"]

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_no_backend_configured_no_install_hint(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        """When no backend configured, backend_package has no install_hint."""
        mock_config.return_value = {
            "provider": "langchain",
            "backend": None,
            "model": None,
            "api_key": None,
            "base_url": None,
            "api_version": None,
        }
        mock_pkg.return_value = True
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert result["backend_package"]["ok"] is False
        assert "install_hint" not in result["backend_package"]


class TestModelCheckInVerify:
    """Wiring of model_check into verify_langchain()."""

    _CONFIG = {
        "provider": "langchain",
        "backend": "openai",
        "model": "gpt-4o",
        "api_key": "sk-test1234test5678",
        "base_url": None,
        "api_version": None,
    }

    @patch(f"{_PROVIDER_CHECKS}._list_models_for_backend")
    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_model_check_ok_when_listed(
        self,
        mock_config: MagicMock,
        mock_pkg: MagicMock,
        mock_list: MagicMock,
    ) -> None:
        mock_config.return_value = dict(self._CONFIG)
        mock_pkg.return_value = True
        mock_list.return_value = {"ok": True, "value": ["gpt-4o", "gpt-3.5-turbo"]}
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain(check_models=True)
        assert result["model_check"]["ok"] is True
        assert result["model_check"]["value"] == "gpt-4o found on server"

    @patch(f"{_PROVIDER_CHECKS}._list_models_for_backend")
    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_wrong_model_warns_but_keeps_overall_ok(
        self,
        mock_config: MagicMock,
        mock_pkg: MagicMock,
        mock_list: MagicMock,
    ) -> None:
        mock_config.return_value = dict(self._CONFIG)
        mock_pkg.return_value = True
        mock_list.return_value = {"ok": True, "value": ["gpt-4p", "gpt-3.5-turbo"]}
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain(check_models=True)
        assert result["model_check"]["ok"] is None
        assert "not offered by the server" in result["model_check"]["value"]
        assert result["overall_ok"] is True

    @patch(f"{_PROVIDER_CHECKS}._list_models_for_backend")
    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_failed_listing_keeps_overall_ok(
        self,
        mock_config: MagicMock,
        mock_pkg: MagicMock,
        mock_list: MagicMock,
    ) -> None:
        mock_config.return_value = dict(self._CONFIG)
        mock_pkg.return_value = True
        mock_list.return_value = {
            "ok": False,
            "value": [],
            "error": "boom",
            "error_type": "unknown",
        }
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain(check_models=True)
        assert result["model_check"]["ok"] is None
        assert "does not expose /models" in result["model_check"]["value"]
        assert result["overall_ok"] is True

    @patch(f"{_PROVIDER_CHECKS}._check_package_installed")
    @patch("mcp_coder.llm.providers.langchain.verification._load_langchain_config")
    def test_absent_without_check_models(
        self, mock_config: MagicMock, mock_pkg: MagicMock
    ) -> None:
        mock_config.return_value = dict(self._CONFIG)
        mock_pkg.return_value = True
        with patch.dict("os.environ", {}, clear=True):
            result = verify_langchain()
        assert "model_check" not in result


class TestModelCheckLabel:
    """Without a label entry the row renders as the raw dict key."""

    def test_label_map_entry(self) -> None:
        from mcp_coder.cli.commands.verify_formatting import _LABEL_MAP

        assert _LABEL_MAP["model_check"] == "Model available"
