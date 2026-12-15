"""``mcp-coder watch``'s core: hub snapshots in, the watch contract's lines out.

Specification: ``docs/hub/watch-contract.md``. Imports nothing from ``cli``,
``jenkins_tools`` or ``argparse``.
"""

from .options import Entry, WatchOptions
from .run import run_watch
from .step import StepOutput, Watch

__all__ = ["Entry", "StepOutput", "Watch", "WatchOptions", "run_watch"]
