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


logger = logging.getLogger(__name__)


def setup_logging(
    log_level: str, log_file: str | None = None, console_level: str | None = None
) -> None:
    """Configure logging; a file that cannot be opened falls back to console-only.

    Upstream removes its handlers before it opens the file, so a failed open
    would leave no handler at all. The fallback sets up the console at
    ``console_level`` (or ``log_level``) and logs one notice at OUTPUT, not
    WARNING, which would make Jenkins mark the build UNSTABLE.

    Args:
        log_level: Level for the file sink, and for the console without
            ``console_level``.
        log_file: Optional path to a JSON lines log file.
        console_level: Optional console level used alongside the file.
    """
    try:
        _upstream_setup_logging(log_level, log_file, console_level)
    except OSError as exc:
        _upstream_setup_logging(console_level or log_level)
        logger.log(OUTPUT, "Detailed log file not written (%s): %s", log_file, exc)
    # App-specific third-party suppression, grouped by level
    # INFO level
    logging.getLogger("github.Requester").setLevel(logging.INFO)
    logging.getLogger("openai._base_client").setLevel(logging.INFO)
    logging.getLogger("urllib3.connectionpool").setLevel(logging.INFO)

    # WARNING level
    logging.getLogger("github.GithubRetry").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
