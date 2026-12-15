"""Tests for mcp_coder.utils.argparse_types."""

import argparse
from datetime import time

import pytest

from mcp_coder.utils.argparse_types import positive_float, positive_int, since_arg


@pytest.mark.parametrize(("value", "expected"), [("1", 1), ("42", 42)])
def test_positive_int_accepts_positive(value: str, expected: int) -> None:
    assert positive_int(value) == expected


@pytest.mark.parametrize("value", ["0", "-5", "abc", "1.5", ""])
def test_positive_int_rejects_others(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        positive_int(value)


def test_positive_float_accepts_positive() -> None:
    assert positive_float("1.5") == 1.5


@pytest.mark.parametrize("value", ["0", "-1", "abc"])
def test_positive_float_rejects_others(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        positive_float(value)


def test_since_arg_clock_time() -> None:
    assert since_arg("14:32") == time(14, 32)


def test_since_arg_minutes() -> None:
    assert since_arg("120") == 120.0


def test_since_arg_rejects_invalid_clock_time() -> None:
    with pytest.raises(ValueError):
        since_arg("25:00")


def test_since_arg_rejects_non_positive_minutes() -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        since_arg("0")
