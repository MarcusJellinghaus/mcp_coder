"""Raw dict of the bundled labels file, for tests of the validator and the builder."""

from importlib import resources
from typing import Any

from mcp_coder.config.label_config import _read_labels_file


def bundled_labels_config() -> dict[str, Any]:
    """Return the bundled labels file as a fresh raw dict (not validated)."""
    return _read_labels_file(resources.files("mcp_coder.config") / "labels.json")
