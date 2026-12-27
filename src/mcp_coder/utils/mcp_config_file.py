"""MCP config file name for the current operating system."""

import platform

_MCP_CONFIG_FILES: dict[str, str] = {
    "Windows": ".mcp.json",
    "Darwin": ".mcp.macos.json",
    "Linux": ".mcp.linux.json",
}


def mcp_config_file_name() -> str:
    """Return the MCP config file name for this system; ``.mcp.json`` if unknown.

    ``platform.system()`` is looked up through the ``platform`` module at call
    time, not imported by name: tests that patch ``platform.system`` via any
    importing module (e.g. ``...vscodeclaude.workspace.platform.system``) patch
    the shared module object and so reach this function too.

    Returns:
        The file name only, without a directory.
    """
    return _MCP_CONFIG_FILES.get(platform.system(), ".mcp.json")
