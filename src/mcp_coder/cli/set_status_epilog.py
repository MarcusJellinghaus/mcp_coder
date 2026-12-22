"""Status label listing for the set-status command's help epilog and errors.

Kept free of GitHub and git imports so the parser can build the epilog cheaply.
"""

import logging

from ..config.label_config import LabelCatalogue, load_label_catalogue

logger = logging.getLogger(__name__)


def format_status_labels(labels: LabelCatalogue) -> str:
    """Format available status labels as an aligned table.

    Args:
        labels: Label catalogue; its statuses are listed in file order.

    Returns:
        Formatted string with label names and descriptions.
    """
    infos = list(labels.statuses.values())
    max_width = max(len(info.name) for info in infos) + 2
    lines = ["Available status labels:"]
    for info in infos:
        lines.append(f"  {info.name:<{max_width}} {info.description}")
    return "\n".join(lines)


def build_set_status_epilog() -> str:
    """Build epilog text with available labels from config.

    Returns:
        Formatted string with available status labels,
        or a neutral fallback message if the labels cannot be loaded.
    """
    try:
        return format_status_labels(load_label_catalogue())
    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        # Log at debug level to aid troubleshooting (Decision #9)
        logger.debug(f"Failed to build set-status epilog: {e}")
        return "Status labels could not be loaded."
