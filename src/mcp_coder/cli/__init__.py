"""Command-line interface of `mcp-coder`.

Responsibility:
    Argument parsing and command routing for `mcp-coder`. `registry.py` lists
    every command; a command is one registry entry plus one module with
    `configure_<name>(parser)` and its handler, imported only on dispatch.
    Commands are thin and delegate to the packages below.

Not here:
    - workflow logic → `workflows` / `workflow_steps`
    - hub window → `hub`
    - interactive chat → `icoder`
"""

from .main import main

__all__ = ["main"]
