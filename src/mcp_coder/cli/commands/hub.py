"""``mcp-coder hub``: open the hub window over all configured repos.

Thin front end (D-24): builds ``HubOptions`` and hands over to ``run_hub``.
PySide6 is an optional extra, so ``run_hub`` is imported lazily and a missing
Qt install becomes an install hint instead of a traceback.
"""

from __future__ import annotations

import argparse
import sys

from ...hub.core.options import HubOptions

INSTALL_HINT = 'mcp-coder hub needs PySide6. Install with: pip install "mcp-coder[hub]"'
_QT_PACKAGES = frozenset({"PySide6", "shiboken6"})


def execute_hub(args: argparse.Namespace) -> int:
    """Run the hub window.

    Returns:
        ``run_hub``'s exit code, or 1 when PySide6 is not installed.

    Raises:
        ImportError: Any import failure other than a missing PySide6 / shiboken6
            top-level package.
    """
    options = HubOptions(no_launch=args.no_launch, minimized=args.minimized)
    try:
        from ...hub.ui.app import run_hub  # noqa: PLC0415  # optional extra

        return run_hub(options)
    except ImportError as exc:
        if exc.name not in _QT_PACKAGES:
            raise
        print(INSTALL_HINT, file=sys.stderr)
        return 1


def configure_hub(parser: argparse.ArgumentParser) -> None:
    """Add the hub command's arguments."""
    parser.add_argument(
        "--no-launch",
        action="store_true",
        help="Turn Launch interactive / bot off for this run (not saved)",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Start in the tray with the window hidden (not saved)",
    )
