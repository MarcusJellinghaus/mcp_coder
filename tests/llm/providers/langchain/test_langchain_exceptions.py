"""Tests for mcp_coder.llm.providers.langchain._exceptions.

Tests custom exception classes, error tuples, message helpers,
and Google auth error detection.
"""

import ssl
import sys
from collections.abc import Callable
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.providers.langchain._exceptions import (
    LLMAuthError,
    LLMConnectionError,
    LLMMCPLaunchError,
    anthropic_auth_errors,
    connection_errors,
    google_client_errors,
    is_google_auth_error,
    openai_auth_errors,
    raise_auth_error,
    raise_connection_error,
)
from mcp_coder.llm.providers.langchain._setup import _handle_provider_error


class TestLLMConnectionError:
    """Tests for LLMConnectionError exception class."""

    def test_is_subclass_of_connection_error(self) -> None:
        """LLMConnectionError inherits from ConnectionError."""
        assert issubclass(LLMConnectionError, ConnectionError)

    def test_can_be_caught_as_connection_error(self) -> None:
        """except ConnectionError catches LLMConnectionError."""
        with pytest.raises(ConnectionError):
            raise LLMConnectionError("test")


class TestLLMAuthError:
    """Tests for LLMAuthError exception class."""

    def test_is_subclass_of_exception(self) -> None:
        """LLMAuthError inherits from Exception."""
        assert issubclass(LLMAuthError, Exception)

    def test_not_subclass_of_connection_error(self) -> None:
        """LLMAuthError is separate from ConnectionError."""
        assert not issubclass(LLMAuthError, ConnectionError)


class TestRaiseConnectionError:
    """Tests for raise_connection_error helper."""

    def test_raises_llm_connection_error(self) -> None:
        """raise_connection_error raises LLMConnectionError."""
        with pytest.raises(LLMConnectionError):
            raise_connection_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=OSError("connection refused"),
            )

    def test_message_contains_provider_and_original(self) -> None:
        """Error message includes provider name and original error text."""
        with pytest.raises(LLMConnectionError, match="OpenAI") as exc_info:
            raise_connection_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=OSError("connection refused"),
            )
        assert "connection refused" in str(exc_info.value)

    def test_message_contains_env_var_hint(self) -> None:
        """Error message includes the environment variable name."""
        with pytest.raises(LLMConnectionError) as exc_info:
            raise_connection_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=OSError("fail"),
            )
        assert "OPENAI_API_KEY" in str(exc_info.value)

    def test_message_contains_ssl_hint(self) -> None:
        """Error message includes OS-trust-store / env var SSL hint for SSL errors."""
        with pytest.raises(LLMConnectionError) as exc_info:
            raise_connection_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=ssl.SSLError("certificate verify failed"),
            )
        message = str(exc_info.value)
        assert "truststore" in message
        assert "SSL_CERT_FILE" in message
        assert "REQUESTS_CA_BUNDLE" in message
        # Hint should no longer recommend an installable extra.
        assert "pip install mcp-coder[truststore]" not in message

    def test_no_ssl_hint_for_non_ssl_error(self) -> None:
        """Error message omits SSL hint when the cause is not an SSL error."""
        with pytest.raises(LLMConnectionError) as exc_info:
            raise_connection_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=ConnectionRefusedError("refused"),
            )
        assert "truststore" not in str(exc_info.value)

    def test_message_contains_base_url_hint_when_provided(self) -> None:
        """Error message includes base_url hint when provided."""
        with pytest.raises(LLMConnectionError) as exc_info:
            raise_connection_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=OSError("fail"),
                base_url_hint="https://custom.example.com",
            )
        assert "https://custom.example.com" in str(exc_info.value)

    def test_message_omits_base_url_hint_when_empty(self) -> None:
        """Error message has no base_url line when not provided."""
        with pytest.raises(LLMConnectionError) as exc_info:
            raise_connection_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=OSError("fail"),
            )
        assert "base_url" not in str(exc_info.value).lower().split("check:")[0]

    def test_chains_original_exception(self) -> None:
        """__cause__ is set to the original exception."""
        original = OSError("connection refused")
        with pytest.raises(LLMConnectionError) as exc_info:
            raise_connection_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=original,
            )
        assert exc_info.value.__cause__ is original


class TestRaiseAuthError:
    """Tests for raise_auth_error helper."""

    def test_raises_llm_auth_error(self) -> None:
        """raise_auth_error raises LLMAuthError."""
        with pytest.raises(LLMAuthError):
            raise_auth_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=Exception("401 Unauthorized"),
            )

    def test_message_contains_provider_and_original(self) -> None:
        """Error message includes provider name and original error text."""
        with pytest.raises(LLMAuthError, match="Anthropic") as exc_info:
            raise_auth_error(
                provider="Anthropic",
                env_var="ANTHROPIC_API_KEY",
                original=Exception("401 Unauthorized"),
            )
        assert "401 Unauthorized" in str(exc_info.value)

    def test_message_contains_env_var_hint(self) -> None:
        """Error message includes the environment variable name."""
        with pytest.raises(LLMAuthError) as exc_info:
            raise_auth_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=Exception("auth fail"),
            )
        assert "OPENAI_API_KEY" in str(exc_info.value)

    def test_message_does_not_contain_ssl_hint(self) -> None:
        """Auth errors should not mention SSL/truststore."""
        with pytest.raises(LLMAuthError) as exc_info:
            raise_auth_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=Exception("auth fail"),
            )
        assert "truststore" not in str(exc_info.value)
        assert "SSL_CERT_FILE" not in str(exc_info.value)

    def test_chains_original_exception(self) -> None:
        """__cause__ is set to the original exception."""
        original = Exception("401 Unauthorized")
        with pytest.raises(LLMAuthError) as exc_info:
            raise_auth_error(
                provider="OpenAI",
                env_var="OPENAI_API_KEY",
                original=original,
            )
        assert exc_info.value.__cause__ is original


class TestIsGoogleAuthError:
    """Tests for is_google_auth_error helper."""

    def test_returns_true_for_401(self) -> None:
        """Returns True for ClientError with code=401."""
        exc = MagicMock()
        exc.code = 401
        with patch(
            "mcp_coder.llm.providers.langchain._exceptions.google_client_errors",
            return_value=(type(exc),),
        ):
            assert is_google_auth_error(exc) is True

    def test_returns_true_for_403(self) -> None:
        """Returns True for ClientError with code=403."""
        exc = MagicMock()
        exc.code = 403
        with patch(
            "mcp_coder.llm.providers.langchain._exceptions.google_client_errors",
            return_value=(type(exc),),
        ):
            assert is_google_auth_error(exc) is True

    def test_returns_false_for_other_codes(self) -> None:
        """Returns False for ClientError with non-auth codes."""
        exc = MagicMock()
        exc.code = 500
        with patch(
            "mcp_coder.llm.providers.langchain._exceptions.google_client_errors",
            return_value=(type(exc),),
        ):
            assert is_google_auth_error(exc) is False

    def test_returns_false_for_non_client_error(self) -> None:
        """Returns False for plain Exception."""
        exc = Exception("not a client error")
        assert is_google_auth_error(exc) is False

    def test_returns_false_when_google_not_installed(self) -> None:
        """Returns False when google_client_errors() is empty."""
        exc = MagicMock()
        exc.code = 401
        with patch(
            "mcp_coder.llm.providers.langchain._exceptions.google_client_errors",
            return_value=(),
        ):
            assert is_google_auth_error(exc) is False


class TestErrorTuples:
    """Tests for the error-tuple functions."""

    def test_connection_errors_excludes_oserror(self) -> None:
        """OSError is deliberately excluded so local MCP launch failures
        (FileNotFoundError / PermissionError) are not reclassified as
        remote connection errors."""
        assert OSError not in connection_errors()
        assert ConnectionError in connection_errors()

    def test_connection_errors_contains_httpx_connect_error(self) -> None:
        """httpx transport types are included once httpx is loaded."""
        try:
            import httpx
        except ImportError:
            pytest.skip("httpx not installed")
        assert httpx.ConnectError in connection_errors()

    def test_openai_auth_tuple_is_tuple(self) -> None:
        """openai_auth_errors() returns a tuple."""
        assert isinstance(openai_auth_errors(), tuple)

    def test_anthropic_auth_tuple_is_tuple(self) -> None:
        """anthropic_auth_errors() returns a tuple."""
        assert isinstance(anthropic_auth_errors(), tuple)

    def test_google_client_tuple_is_tuple(self) -> None:
        """google_client_errors() returns a tuple."""
        assert isinstance(google_client_errors(), tuple)


class _FakeErrA(Exception):
    """Stand-in for a vendor SDK exception class."""


class _FakeErrB(Exception):
    """Second stand-in for a vendor SDK exception class."""


_ProbeFn = Callable[[], tuple[type[Exception], ...]]

_PROBE_CASES = [
    pytest.param(
        connection_errors,
        "httpx",
        SimpleNamespace(ConnectError=_FakeErrA, ConnectTimeout=_FakeErrB),
        (_FakeErrA, _FakeErrB, ConnectionError),
        id="connection_errors",
    ),
    pytest.param(
        openai_auth_errors,
        "openai",
        SimpleNamespace(AuthenticationError=_FakeErrA),
        (_FakeErrA,),
        id="openai_auth_errors",
    ),
    pytest.param(
        anthropic_auth_errors,
        "anthropic",
        SimpleNamespace(AuthenticationError=_FakeErrA),
        (_FakeErrA,),
        id="anthropic_auth_errors",
    ),
    pytest.param(
        google_client_errors,
        "google.genai.errors",
        SimpleNamespace(ClientError=_FakeErrA),
        (_FakeErrA,),
        id="google_client_errors",
    ),
]

_AUTH_PROBE_CASES = [
    pytest.param(openai_auth_errors, "openai", id="openai_auth_errors"),
    pytest.param(anthropic_auth_errors, "anthropic", id="anthropic_auth_errors"),
    pytest.param(
        google_client_errors, "google.genai.errors", id="google_client_errors"
    ),
]

_NOT_LOADED_STATES = ["none", "mock", "absent"]


def _set_not_loaded(key: str, state: str) -> None:
    """Make ``sys.modules[key]`` None, a MagicMock, or absent.

    Must run inside ``patch.dict(sys.modules)`` so the change is undone.
    """
    if state == "none":
        sys.modules[key] = None  # type: ignore[assignment]
    elif state == "mock":
        sys.modules[key] = MagicMock()
    else:
        sys.modules.pop(key, None)


class TestSdkProbe:
    """The probe functions read ``sys.modules`` at call time and never import."""

    @pytest.mark.parametrize(("probe", "key", "stub", "expected"), _PROBE_CASES)
    def test_reads_loaded_module(
        self,
        probe: _ProbeFn,
        key: str,
        stub: SimpleNamespace,
        expected: tuple[type[Exception], ...],
    ) -> None:
        """Each function reads the classes from its exact sys.modules key."""
        with patch.dict(sys.modules, {key: stub}):
            assert probe() == expected

    @pytest.mark.parametrize("state", _NOT_LOADED_STATES)
    @pytest.mark.parametrize(("probe", "key"), _AUTH_PROBE_CASES)
    def test_returns_fallback_when_not_loaded(
        self, probe: _ProbeFn, key: str, state: str
    ) -> None:
        """Auth probes return () when the SDK is None, a mock, or absent."""
        with patch.dict(sys.modules):
            _set_not_loaded(key, state)
            assert probe() == ()

    @pytest.mark.parametrize("state", _NOT_LOADED_STATES)
    def test_connection_errors_fallback(self, state: str) -> None:
        """Without a real httpx module only ConnectionError remains."""
        with patch.dict(sys.modules):
            _set_not_loaded("httpx", state)
            assert connection_errors() == (ConnectionError,)


class TestLLMMCPLaunchError:
    """Tests for LLMMCPLaunchError exception class."""

    def test_llm_mcp_launch_error_hierarchy(self) -> None:
        """LLMMCPLaunchError is a plain Exception, not a ConnectionError,
        and is not treated as a connection error by the provider helpers."""
        assert issubclass(LLMMCPLaunchError, Exception)
        assert not issubclass(LLMMCPLaunchError, ConnectionError)
        assert LLMMCPLaunchError not in connection_errors()


class TestHandleProviderErrorLocalLaunchFailures:
    """_handle_provider_error must not rewrap local MCP launch errors."""

    def test_handle_provider_error_passes_through_filenotfound(self) -> None:
        """FileNotFoundError from a local launch is not rewrapped."""
        # Implicit assertion: no exception raised. The helper returns None
        # via fall-through; the meaningful behavior is that it does not
        # raise LLMConnectionError.
        _handle_provider_error(FileNotFoundError("nope"), "openai")

    def test_handle_provider_error_passes_through_permission_error(self) -> None:
        """PermissionError from a local launch is not rewrapped."""
        _handle_provider_error(PermissionError("denied"), "openai")
