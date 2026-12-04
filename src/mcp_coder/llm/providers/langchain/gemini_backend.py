"""LangChain Google Gemini backend.

Raises ImportError with installation instructions if langchain_google_genai
is not installed.
"""

from __future__ import annotations

import os
from typing import Any

from ._product import BACKEND_EXTRAS

# pylint: disable=import-error
try:
    from langchain_google_genai import ChatGoogleGenerativeAI
    from pydantic import SecretStr
except ImportError as exc:
    raise ImportError(
        "LangChain Gemini backend requires extra dependencies.\n"
        f'Install with: pip install "{BACKEND_EXTRAS["gemini"]}"'
    ) from exc


# Gemini SDK (google-genai) does not support custom httpx clients or SSL
# contexts. Proxy/SSL relies on the global truststore activation done at CLI
# entry by mcp_coder.utils.ssl_setup.ensure_truststore(). See issue #562.
def create_gemini_model(
    model: str,
    api_key: str | None,
    timeout: int = 30,
) -> ChatGoogleGenerativeAI:
    """Create a Gemini chat model without invoking it.

    Returns:
        Configured ChatGoogleGenerativeAI instance.
    """
    effective_api_key = os.getenv("GEMINI_API_KEY") or api_key
    kwargs: dict[str, Any] = {
        "model": model,
        "timeout": timeout,
    }
    if effective_api_key:
        kwargs["google_api_key"] = SecretStr(effective_api_key)
    return ChatGoogleGenerativeAI(**kwargs)
