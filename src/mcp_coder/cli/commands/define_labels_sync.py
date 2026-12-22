"""Label sync to GitHub for define-labels.

Calculates and applies workflow label changes; create-only labels (ignore +
hub labels) are only created when missing, never updated or deleted.
"""

import logging
from pathlib import Path

from ...config.label_config import is_status_label
from ...mcp_workspace_github import LabelsManager

logger = logging.getLogger(__name__)


def _log_dry_run_changes(changes: dict[str, list[str]]) -> None:
    """Log preview of label changes in dry-run mode."""
    logger.info("DRY RUN MODE - Preview of changes:")
    if changes["created"]:
        logger.info(
            f"  Would create {len(changes['created'])} labels: "
            f"{', '.join(changes['created'])}"
        )
    if changes["updated"]:
        logger.info(
            f"  Would update {len(changes['updated'])} labels: "
            f"{', '.join(changes['updated'])}"
        )
    if changes["deleted"]:
        logger.info(
            f"  Would delete {len(changes['deleted'])} labels: "
            f"{', '.join(changes['deleted'])}"
        )
    if changes["unchanged"]:
        logger.info(f"  {len(changes['unchanged'])} labels unchanged")
    if changes.get("ignore_created"):
        logger.info(
            f"  Would create {len(changes['ignore_created'])} create-only labels: "
            f"{', '.join(changes['ignore_created'])}"
        )


def calculate_label_changes(
    existing_labels: list[tuple[str, str, str]],
    target_labels: list[tuple[str, str, str]],
) -> dict[str, list[str]]:
    """Pure function to calculate label changes without side effects.

    Compares existing GitHub labels against target labels to determine
    which labels need to be created, updated, deleted, or are unchanged.
    Only status-* labels are considered for deletion.

    Args:
        existing_labels: List of (name, color, description) tuples from GitHub
        target_labels: List of (name, color, description) tuples to apply

    Returns:
        Dict with keys: 'created', 'updated', 'deleted', 'unchanged'
        Each value is a list of label names

    Example:
        >>> existing = [("status-01:created", "10b981", "Fresh issue")]
        >>> target = [("status-01:created", "NEWCOL", "Updated desc")]
        >>> result = calculate_label_changes(existing, target)
        >>> result['updated']
        ['status-01:created']
    """
    # Initialize result dict with empty lists
    result: dict[str, list[str]] = {
        "created": [],
        "updated": [],
        "deleted": [],
        "unchanged": [],
    }

    # Build existing_map keyed by label name for O(1) lookup
    # Map format: {label_name: (color, description)}
    existing_map: dict[str, tuple[str, str]] = {
        name: (color, description) for name, color, description in existing_labels
    }

    # Build target_names set for O(1) lookup during deletion check
    target_names = {name for name, _, _ in target_labels}

    # Process target labels: determine create, update, or unchanged
    for name, color, description in target_labels:
        if name not in existing_map:
            # Label doesn't exist - needs to be created
            result["created"].append(name)
        else:
            # Label exists - check if update needed
            existing_color, existing_description = existing_map[name]
            if existing_color == color and existing_description == description:
                # No changes needed - identical
                result["unchanged"].append(name)
            else:
                # Color or description differs - needs update
                result["updated"].append(name)

    # Process existing labels: find status-* labels to delete
    # Only delete labels starting with 'status-' that are not in target
    for name in existing_map:
        if is_status_label(name) and name not in target_names:
            result["deleted"].append(name)

    return result


def calculate_ignore_label_changes(
    existing_labels: list[tuple[str, str, str]],
    ignore_labels: list[tuple[str, str, str]],
) -> dict[str, list[str]]:
    """Diff create-only labels against GitHub; names/colors ignore case, colors '#'.

    Args:
        existing_labels: List of (name, color, description) tuples from GitHub
        ignore_labels: (name, color, description) of create-only (ignore + hub) labels

    Returns:
        Dict with keys 'ignore_created', 'ignore_unchanged', 'ignore_differs',
        each a list of create-only label names in configured case. A differing
        label is logged, never updated.
    """
    on_github = {n.lower(): (n, c, d) for n, c, d in existing_labels}
    result: dict[str, list[str]] = {
        "ignore_created": [],
        "ignore_unchanged": [],
        "ignore_differs": [],
    }
    for name, color, description in ignore_labels:
        found = on_github.get(name.lower())
        if found is None:
            result["ignore_created"].append(name)
            continue
        found_name, found_color, found_description = found
        if (
            found_name == name
            and found_color.lstrip("#").lower() == color.lstrip("#").lower()
            and found_description == description
        ):
            result["ignore_unchanged"].append(name)
        else:
            logger.info(
                f"Label '{name}' differs on GitHub "
                f"(GitHub: '{found_name}', #{found_color.lstrip('#')}, "
                f"'{found_description}'; labels.json: '{name}', "
                f"#{color.lstrip('#')}, '{description}') - left unchanged"
            )
            result["ignore_differs"].append(name)
    return result


def apply_labels(
    project_dir: Path,
    workflow_labels: list[tuple[str, str, str]],
    dry_run: bool = False,
    *,
    ignore_labels: list[tuple[str, str, str]] | None = None,
) -> dict[str, list[str]]:
    """Apply workflow labels to repository.

    Orchestrator function that:
    1. Fetches existing labels from GitHub
    2. Calculates required changes
    3. Applies changes via LabelsManager API calls (unless dry_run=True)
    4. Logs all actions at INFO level
    5. Raises exceptions on any API error

    Create-only labels (ignore + hub labels) are only created when missing on
    GitHub (after the workflow-label create/update/delete); never updated or deleted.

    Args:
        project_dir: Path to project directory (must be git repo)
        workflow_labels: List of (name, color, description) tuples for target labels
        dry_run: If True, only preview changes without applying
        ignore_labels: Optional (name, color, description) tuples of create-only
            labels (ignore + hub labels); None skips create-only sync entirely

    Returns:
        Dict with keys: 'created', 'updated', 'deleted', 'unchanged'
        Each value is a list of label names. When ignore_labels is not None,
        also 'ignore_created', 'ignore_unchanged', 'ignore_differs'.

    Raises:
        RuntimeError: On API errors during label operations
    """
    try:
        # Initialize LabelsManager (validates token and repo connection)
        labels_manager = LabelsManager(project_dir)
    except (
        ValueError,
        Exception,
    ) as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        raise RuntimeError(f"Failed to initialize LabelsManager: {e}") from e

    # Fetch existing labels from GitHub
    try:
        existing_labels_data = labels_manager.get_labels()
    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        raise RuntimeError(f"Failed to fetch existing labels: {e}") from e

    # Convert LabelData list to tuple format for calculate_label_changes
    existing_labels = [
        (label["name"], label["color"], label["description"])
        for label in existing_labels_data
    ]

    # Calculate required changes
    changes = calculate_label_changes(existing_labels, workflow_labels)
    if ignore_labels is not None:
        changes.update(calculate_ignore_label_changes(existing_labels, ignore_labels))

    # Preview mode - log and return without applying
    if dry_run:
        _log_dry_run_changes(changes)
        return changes

    # Build lookup map for target label details
    target_map = {
        name: (color, description) for name, color, description in workflow_labels
    }

    # Apply changes - CREATE new labels
    for label_name in changes["created"]:
        color, description = target_map[label_name]
        try:
            labels_manager.create_label(label_name, color, description)
            logger.info(f"Created: {label_name}")
        except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
            raise RuntimeError(f"Failed to create label '{label_name}': {e}") from e

    # Apply changes - UPDATE existing labels
    for label_name in changes["updated"]:
        color, description = target_map[label_name]
        try:
            labels_manager.update_label(
                label_name, color=color, description=description
            )
            logger.info(f"Updated: {label_name}")
        except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
            raise RuntimeError(f"Failed to update label '{label_name}': {e}") from e

    # Apply changes - DELETE obsolete status-* labels
    for label_name in changes["deleted"]:
        try:
            labels_manager.delete_label(label_name)
            logger.info(f"Deleted: {label_name}")
        except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
            raise RuntimeError(f"Failed to delete label '{label_name}': {e}") from e

    # Unchanged labels - skip API calls (idempotent)
    # No logging for unchanged labels to reduce noise

    # CREATE missing create-only labels; target_map holds workflow labels only
    ignore_map = {n: (c, d) for n, c, d in ignore_labels or []}
    for label_name in changes.get("ignore_created", []):
        color, description = ignore_map[label_name]
        try:
            created = labels_manager.create_label(label_name, color, description)
        except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
            raise RuntimeError(f"Failed to create label '{label_name}': {e}") from e
        if not created:
            raise RuntimeError(
                f"Failed to create label '{label_name}': GitHub did not create it"
            )
        logger.info(f"Created label: {label_name}")

    return changes
