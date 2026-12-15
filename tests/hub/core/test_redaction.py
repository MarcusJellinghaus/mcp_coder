"""Tests of ``scrub_text``: tokens and sensitive pairs redacted, SHAs kept."""

from __future__ import annotations

from mcp_coder.hub.core.redaction import scrub_text

SHA = "0123456789abcdef0123456789abcdef01234567"


def test_scrub_github_tokens() -> None:
    classic = "ghp_" + "a1B2" * 9
    fine = "github_pat_" + "x1_Y" * 10
    text = scrub_text(f"use {classic} or {fine} now")
    assert classic not in text
    assert fine not in text
    assert "***" in text
    assert text.startswith("use ")


def test_scrub_bearer() -> None:
    text = scrub_text("Authorization: Bearer abc.def")
    assert "abc.def" not in text
    assert "***" in text
    assert "Authorization" in text


def test_scrub_pairs_keep_key() -> None:
    text = scrub_text("call api_token=abc123 done")
    assert "abc123" not in text
    assert "api_token=***" in text
    text = scrub_text('{"password": "hunter2"}')
    assert "hunter2" not in text
    assert "password" in text
    assert "***" in text


def test_scrub_pair_with_bearer_value() -> None:
    for raw in ("token: Bearer abc.def", "auth_token=Bearer abc.def"):
        text = scrub_text(raw)
        assert "abc" not in text
        assert "def" not in text
        assert "***" in text


def test_scrub_keeps_sha() -> None:
    assert scrub_text(SHA) == SHA
    assert scrub_text(f"head_sha={SHA}") == f"head_sha={SHA}"
