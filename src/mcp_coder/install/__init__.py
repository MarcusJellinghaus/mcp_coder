"""Install mcp-coder (and/or related projects) into a target environment.

Responsibility:
    Provisions a target environment for ``mcp-coder install`` (Python
    packages). Also backs ``mcp-coder setup``: :mod:`.project_setup` runs the
    project's ``[tool.mcp-coder.setup]`` steps (the ``python`` built-in calls
    :func:`install`), :mod:`.setup_state` owns the setup record. The install
    run is idempotent (upgrades in place unless ``--clean``) and never blocks
    on user input.

Not here:
    - staging non-package files (``.mcp.json``, ``.claude/``) → the caller
    - loading ``[tool.mcp-coder.setup]`` → ``utils.setup_config``
"""

from __future__ import annotations

from ._env import InstallConfig
from ._runner import install

__all__ = [
    "InstallConfig",
    "install",
]
