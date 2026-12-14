"""Command-line interface of `mcp-coder`.

Responsibility:
    Argument parsing and command routing for `mcp-coder`. Commands are thin,
    one per file, and delegate to the packages below.

Not here:
    - workflow logic → `workflows` / `workflow_steps`
    - hub window → `hub`
    - interactive chat → `icoder`
"""

from .main import main

__all__ = ["main"]
