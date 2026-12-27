"""Tests for the per-system MCP config file name."""

import pytest

from mcp_coder.utils.mcp_config_file import mcp_config_file_name


@pytest.mark.parametrize(
    ("system", "expected"),
    [
        ("Windows", ".mcp.json"),
        ("Darwin", ".mcp.macos.json"),
        ("Linux", ".mcp.linux.json"),
        ("FreeBSD", ".mcp.json"),
    ],
)
def test_mcp_config_file_name(
    system: str, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each system maps to its file; an unknown system gets .mcp.json."""
    monkeypatch.setattr(
        "mcp_coder.utils.mcp_config_file.platform.system", lambda: system
    )
    assert mcp_config_file_name() == expected
