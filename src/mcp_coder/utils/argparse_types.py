"""argparse ``type=`` validators shared by the CLI and the tool scripts."""

import argparse
from datetime import time


def positive_int(value: str) -> int:
    """Parse a positive integer for argparse.

    Args:
        value: Integer string

    Returns:
        The parsed integer

    Raises:
        argparse.ArgumentTypeError: If value is not an integer of at least 1
    """
    try:
        number = int(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"invalid integer: '{value}'") from e
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, got {number}")
    return number


def positive_float(value: str) -> float:
    """Parse a positive number for argparse.

    Args:
        value: Command-line text

    Returns:
        The number

    Raises:
        argparse.ArgumentTypeError: If the text is not a number or not positive
    """
    try:
        number = float(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"invalid number: '{value}'") from e
    if number <= 0:
        raise argparse.ArgumentTypeError(f"must be positive, got {value}")
    return number


def since_arg(value: str) -> float | time:
    """Parse --since: a local clock time HH:MM[:SS], else positive minutes.

    An invalid clock time or a non-positive number is rejected by the
    parser it is passed to.

    Args:
        value: Command-line text

    Returns:
        The clock time, or the number of minutes
    """
    if ":" in value:
        return time.fromisoformat(value)
    minutes: float = positive_float(value)
    return minutes
