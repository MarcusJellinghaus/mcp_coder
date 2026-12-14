"""Tests for mcp_coder.utils.argparse_types."""

import argparse

import pytest

from mcp_coder.utils.argparse_types import positive_int


@pytest.mark.parametrize(("value", "expected"), [("1", 1), ("42", 42)])
def test_positive_int_accepts_positive(value: str, expected: int) -> None:
    assert positive_int(value) == expected


@pytest.mark.parametrize("value", ["0", "-5", "abc", "1.5", ""])
def test_positive_int_rejects_others(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        positive_int(value)
