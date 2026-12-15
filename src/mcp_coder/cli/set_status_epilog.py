"""Status label listing for the set-status command's help epilog and errors.

Kept free of GitHub and git imports so the parser can build the epilog cheaply.
"""

import logging
from typing import Any

from ..config.label_config import get_labels_config_path, load_labels_config

logger = logging.getLogger(__name__)


def format_status_labels(labels_config: dict[str, Any]) -> str:
    """Format available status labels as an aligned table.

    Args:
        labels_config: Loaded labels config dict with 'workflow_labels' key.

    Returns:
        Formatted string with label names and descriptions.
    """
    labels = labels_config["workflow_labels"]
    if not labels:
        return "No labels configured."
    max_width = max(len(label["name"]) for label in labels) + 2
    lines = ["Available status labels:"]
    for label in labels:
        lines.append(f"  {label['name']:<{max_width}} {label['description']}")
    return "\n".join(lines)


def build_set_status_epilog() -> str:
    """Build epilog text with available labels from config.

    Returns:
        Formatted string with available status labels,
        or a neutral fallback message if the labels cannot be loaded.
    """
    try:
        config_path = get_labels_config_path()
        labels_config = load_labels_config(config_path)
        return format_status_labels(labels_config)
    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        # Log at debug level to aid troubleshooting (Decision #9)
        logger.debug(f"Failed to build set-status epilog: {e}")
        return "Status labels could not be loaded."
