"""Redaction of free text: tokens and sensitive ``key=value`` values.

Qt-free and importing only ``mcp_coder.utils``, so all of ``hub/core`` can use
it (nothing in ``hub/core`` may import ``diagnostics``).
"""

from __future__ import annotations

import re

from mcp_coder.utils.log_utils import REDACTED_VALUE, SENSITIVE_KEY_PATTERNS

__all__ = ["scrub_text"]

_KEYS = "|".join(re.escape(p) for p in sorted(SENSITIVE_KEY_PATTERNS))
_TOKEN_RE = re.compile(
    r"\b(?:gh[opsu]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,})"
    r"|\b(?i:bearer)\s+[A-Za-z0-9._~+/=-]+"
)
"""GitHub tokens and ``Bearer <credential>``."""
_PAIR_RE = re.compile(
    rf"\b([\w.-]*(?:{_KEYS})[\w.-]*)([\"']?\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&\"']+)",
    re.IGNORECASE,
)
"""``key=value`` / ``key: value`` whose key contains a sensitive pattern."""


def scrub_text(text: str) -> str:
    """Return ``text`` with tokens and sensitive ``key=value`` values redacted.

    Tokens go first: a pair value stops at whitespace, so ``token=Bearer x``
    needs the token rule. Bare hex is kept, so commit SHAs survive.
    """
    text = _TOKEN_RE.sub(REDACTED_VALUE, text)
    return _PAIR_RE.sub(lambda m: m[1] + m[2] + REDACTED_VALUE, text)
