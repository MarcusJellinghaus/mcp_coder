"""The toolkit_contract shim re-exports mcp-coder-utils' check_toolkit unchanged."""

import mcp_coder_utils.toolkit_contract as upstream

from mcp_coder.utils import toolkit_contract as shim


def test_shim_reexports_check_toolkit() -> None:
    """check_toolkit is the very same object in the shim."""
    assert shim.check_toolkit is upstream.check_toolkit
