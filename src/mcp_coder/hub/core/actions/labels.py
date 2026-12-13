"""Workflow label names for row actions that write or name a status label."""

from __future__ import annotations

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)


def workflow_label_names() -> dict[str, str]:
    """Return the workflow label names by internal id (bundled ``labels.json``)."""
    lookups = build_label_lookups(load_labels_config(get_labels_config_path()))
    return lookups["id_to_name"]
