"""Toolkits shipped with mcp-coder.

Responsibility:
    The toolkits shipped with mcp-coder (`command`). They import only the
    `utils` shims; core reaches them only through the `mcp_coder.toolkits`
    entry points.

Not here:
    - toolkit contract → `utils.toolkit`
    - resolving `argv[0]` for core → `utils.executable`
"""
