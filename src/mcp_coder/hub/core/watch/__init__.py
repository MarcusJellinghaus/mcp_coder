"""``mcp-coder watch``'s core: hub snapshots in, the watch contract's lines out.

Specification: ``docs/hub/watch-contract.md``. Imports nothing from ``cli``,
``jenkins_tools`` or ``argparse``.
"""

from .epic_watch import EpicWatch
from .options import Entry, WatchOptions
from .run import create_watch, run_watch
from .step import StepOutput, Watch

__all__ = [
    "EpicWatch",
    "Entry",
    "StepOutput",
    "Watch",
    "WatchOptions",
    "create_watch",
    "run_watch",
]
