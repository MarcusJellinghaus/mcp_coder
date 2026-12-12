"""Logging utilities shim — re-exports from mcp_coder_utils.

This module delegates to mcp_coder_utils.log_utils and mcp_coder_utils.redaction,
adding app-specific third-party log suppression in setup_logging().
"""

import logging

from mcp_coder_utils.log_utils import (
    OUTPUT,
    STANDARD_LOG_FIELDS,
    CleanFormatter,
    ExtraFieldsFormatter,
    log_function_call,
)
from mcp_coder_utils.log_utils import setup_logging as _upstream_setup_logging
from mcp_coder_utils.redaction import (
    REDACTED_VALUE,
    SENSITIVE_KEY_PATTERNS,
    RedactableDict,
    token_fingerprint,
)

__all__ = [
    "OUTPUT",
    "STANDARD_LOG_FIELDS",
    "CleanFormatter",
    "ExtraFieldsFormatter",
    "log_function_call",
    "setup_logging",
    "REDACTED_VALUE",
    "SENSITIVE_KEY_PATTERNS",
    "RedactableDict",
    "token_fingerprint",
]


def setup_logging(log_level: str, log_file: str | None = None) -> None:
    """Configure logging with app-specific third-party log suppression."""
    _upstream_setup_logging(log_level, log_file)
    # App-specific third-party suppression, grouped by level
    # INFO level
    logging.getLogger("github.Requester").setLevel(logging.INFO)
    logging.getLogger("openai._base_client").setLevel(logging.INFO)
    logging.getLogger("urllib3.connectionpool").setLevel(logging.INFO)

    # WARNING level
    logging.getLogger("github.GithubRetry").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
