"""Install mcp-coder (and/or related projects) into a target environment.

Backs the ``mcp-coder install`` subcommand. The package also backs
``mcp-coder setup`` via :mod:`.project_setup`, which runs a project's
language-neutral ``[tool.mcp-coder.setup]`` steps; its ``python`` built-in
calls :func:`install`.

Scope of :func:`install`: Python packages only. Files that need to be staged
alongside the install (e.g. ``.mcp.json``, ``.claude/``) are the caller's
responsibility.

The run is idempotent — re-running upgrades in place unless ``--clean`` — and
never blocks on user input.
"""

from __future__ import annotations

from ._env import InstallConfig
from ._runner import install

__all__ = [
    "InstallConfig",
    "install",
]
