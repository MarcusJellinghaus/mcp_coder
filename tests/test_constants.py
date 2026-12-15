"""Tests for project-wide constants."""

from mcp_coder.constants import SUPPORTED_PROVIDERS


def test_supported_providers_contains_expected_values() -> None:
    """Test SUPPORTED_PROVIDERS contains exactly claude, langchain, copilot."""
    assert {"claude", "langchain", "copilot"} == SUPPORTED_PROVIDERS


def test_supported_providers_is_frozenset() -> None:
    """Test SUPPORTED_PROVIDERS is a frozenset (immutable)."""
    assert isinstance(SUPPORTED_PROVIDERS, frozenset)
