"""argparse ``type=`` validators shared by the CLI and the tool scripts."""

import argparse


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
