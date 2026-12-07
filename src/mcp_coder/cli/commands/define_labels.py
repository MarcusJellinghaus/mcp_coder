"""Define labels CLI command implementation.

This module provides the CLI command interface for defining and applying
workflow status labels to a GitHub repository. Create-only labels (ignore +
hub labels) are only created when missing; never updated or deleted.
"""

import argparse
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from ...config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
    validate_labels_config,
)
from ...mcp_workspace_github import (
    IssueData,
    IssueEventType,
    IssueManager,
    LabelsManager,
)
from ...workflows.utils import resolve_project_dir
from .define_labels_actions import write_github_actions

logger = logging.getLogger(__name__)


class ValidationResults(TypedDict):
    """Results from issue validation."""

    initialized: list[int]  # Issue numbers initialized
    errors: list[dict[str, Any]]  # {'issue': int, 'labels': list[str]}
    warnings: list[
        dict[str, Any]
    ]  # {'issue': int, 'label': str, 'elapsed': int, 'threshold': int}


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


def check_status_labels(
    issue: IssueData,
    workflow_label_names: set[str],
) -> tuple[int, list[str]]:
    """Check how many workflow status labels an issue has.

    Args:
        issue: Issue data containing labels list
        workflow_label_names: Set of all valid workflow status label names

    Returns:
        Tuple of (count, list_of_status_labels) where:
        - count: Number of workflow status labels on the issue
        - list_of_status_labels: List of workflow label names found on the issue
    """
    # Get issue's labels and filter to only workflow labels
    issue_labels = issue["labels"]
    found_labels = [label for label in issue_labels if label in workflow_label_names]
    return (len(found_labels), found_labels)


def initialize_issues(
    issues: list[IssueData],
    workflow_label_names: set[str],
    created_label_name: str,
    issue_manager: IssueManager,
    dry_run: bool = False,
) -> list[int]:
    """Initialize issues without status labels.

    Issues without any workflow status label will be assigned the
    'created' label (typically 'status-01:created').

    Args:
        issues: List of IssueData from repository
        workflow_label_names: Set of all valid workflow status label names
        created_label_name: Name of the 'created' label to apply
        issue_manager: IssueManager instance for API calls
        dry_run: If True, preview changes without applying

    Returns:
        List of issue numbers that were (or would be in dry-run) initialized
    """
    initialized: list[int] = []

    for issue in issues:
        count, _ = check_status_labels(issue, workflow_label_names)
        if count == 0:
            issue_number = issue["number"]
            if not dry_run:
                issue_manager.add_labels(issue_number, created_label_name)
            initialized.append(issue_number)

    return initialized


def calculate_elapsed_minutes(timestamp_str: str) -> int:
    """Calculate minutes elapsed since given ISO timestamp.

    Args:
        timestamp_str: ISO format timestamp (may have 'Z' suffix)

    Returns:
        Integer minutes elapsed
    """
    # Replace 'Z' suffix with '+00:00' for fromisoformat compatibility
    if timestamp_str.endswith("Z"):
        timestamp_str = timestamp_str[:-1] + "+00:00"

    # Parse ISO timestamp
    timestamp = datetime.fromisoformat(timestamp_str)

    # Get current UTC time
    now = datetime.now(UTC)

    # Calculate elapsed minutes
    elapsed_seconds = (now - timestamp).total_seconds()
    return int(elapsed_seconds / 60)


def check_stale_bot_process(
    issue: IssueData,
    label_name: str,
    timeout_minutes: int | None,
    issue_manager: IssueManager,
) -> tuple[bool, int | None]:
    """Check if a bot_busy label has exceeded its timeout threshold.

    Args:
        issue: Issue data containing the bot_busy label
        label_name: Name of the bot_busy label to check
        timeout_minutes: Configured timeout threshold (None if not configured)
        issue_manager: IssueManager instance for API calls

    Returns:
        Tuple of (is_stale, elapsed_minutes or None if not found)
    """
    # If timeout_minutes is None (not configured), log warning and return
    if timeout_minutes is None:
        logger.warning(
            f"stale_timeout_minutes not configured for label '{label_name}', "
            "skipping staleness check"
        )
        return (False, None)

    # Get events for issue
    issue_number = issue["number"]
    events = issue_manager.get_issue_events(issue_number, IssueEventType.LABELED)

    # Filter to events matching the label_name
    label_events = [event for event in events if event["label"] == label_name]

    # If no events found, return (False, None)
    if not label_events:
        return (False, None)

    # Find most recent event by created_at
    most_recent = max(label_events, key=lambda e: e["created_at"])

    # Calculate elapsed minutes
    elapsed = calculate_elapsed_minutes(most_recent["created_at"])

    # Return (is_stale, elapsed)
    return (elapsed > timeout_minutes, elapsed)


def validate_issues(
    issues: list[IssueData],
    labels_config: dict[str, Any],
    issue_manager: IssueManager,
    dry_run: bool = False,  # pylint: disable=unused-argument
) -> ValidationResults:
    """Validate all issues for errors and warnings.

    Checks each issue for:
    1. Multiple status labels (error)
    2. Stale bot_busy processes exceeding timeout (warning)

    Note: dry_run parameter is accepted for API consistency but staleness
    checks always run to provide complete validation reports.

    Args:
        issues: List of IssueData from repository
        labels_config: Full labels configuration with workflow_labels
        issue_manager: IssueManager instance for API calls
        dry_run: Accepted for API consistency (staleness checks always run)

    Returns:
        ValidationResults with errors, warnings, ok lists
    """
    # Build label lookups
    label_lookups = build_label_lookups(labels_config)
    workflow_label_names = label_lookups["all_names"]
    name_to_category = label_lookups["name_to_category"]

    # Build name_to_timeout lookup from config
    name_to_timeout: dict[str, int | None] = {}
    for label in labels_config["workflow_labels"]:
        name_to_timeout[label["name"]] = label.get("stale_timeout_minutes")

    # Initialize results
    results: ValidationResults = {
        "initialized": [],
        "errors": [],
        "warnings": [],
    }

    for issue in issues:
        issue_number = issue["number"]
        count, found_labels = check_status_labels(issue, workflow_label_names)

        if count > 1:
            # Multiple status labels - error
            results["errors"].append({"issue": issue_number, "labels": found_labels})
        elif count == 1:
            # Single status label - check if bot_busy and potentially stale
            label_name = found_labels[0]
            category = name_to_category.get(label_name)

            if category == "bot_busy":
                # Check staleness (runs in dry-run too for complete report)
                timeout = name_to_timeout.get(label_name)
                is_stale, elapsed = check_stale_bot_process(
                    issue, label_name, timeout, issue_manager
                )

                if is_stale and elapsed is not None and timeout is not None:
                    results["warnings"].append(
                        {
                            "issue": issue_number,
                            "label": label_name,
                            "elapsed": elapsed,
                            "threshold": timeout,
                        }
                    )

    return results


def format_validation_summary(
    label_changes: dict[str, list[str]],
    validation_results: ValidationResults,
    repo_url: str,  # pylint: disable=unused-argument
    *,
    init_requested: bool,
    validate_requested: bool,
    gen_actions_requested: bool,
) -> str:
    """Format the complete summary output.

    Args:
        label_changes: Dict with 'created', 'updated', 'deleted', 'unchanged'
            lists; optionally 'ignore_created', 'ignore_unchanged',
            'ignore_differs' (adds the 'Create-only labels:' line)
        validation_results: Results from issue validation
        repo_url: Repository URL (reserved for future use)
        init_requested: Whether --init was requested
        validate_requested: Whether --validate was requested
        gen_actions_requested: Whether --generate-github-actions was requested

    Returns:
        Formatted summary string for printing
    """
    lines: list[str] = []

    # Build "Summary:" header
    lines.append("Summary:")

    # Build "Labels synced:" line with counts
    labels_line = (
        f"  Labels synced: Created={len(label_changes['created'])}, "
        f"Updated={len(label_changes['updated'])}, "
        f"Deleted={len(label_changes['deleted'])}, "
        f"Unchanged={len(label_changes['unchanged'])}"
    )
    lines.append(labels_line)
    if "ignore_created" in label_changes:
        lines.append(
            f"  Create-only labels: Created={len(label_changes['ignore_created'])}, "
            f"Unchanged={len(label_changes['ignore_unchanged'])}, "
            f"Differs={len(label_changes['ignore_differs'])}"
        )

    # Build "Issues initialized:" line with count or "skipped"
    if init_requested:
        initialized_count = len(validation_results["initialized"])
        lines.append(f"  Issues initialized: {initialized_count}")
    else:
        lines.append("  Issues initialized: skipped")

    # Show validation status
    if validate_requested:
        lines.append("  Validation: checked")
    else:
        lines.append("  Validation: skipped")

    # Show GitHub Actions status
    if gen_actions_requested:
        lines.append("  GitHub Actions: generated")
    else:
        lines.append("  GitHub Actions: skipped")

    # Only show errors/warnings when validate was requested
    if validate_requested:
        # If errors: Build "Errors (multiple status labels):" with issue details
        errors = validation_results["errors"]
        if errors:
            lines.append(f"  Errors (multiple status labels): {len(errors)}")
            for error in errors:
                issue_num = error["issue"]
                labels = ", ".join(error["labels"])
                lines.append(f"    - Issue #{issue_num}: {labels}")

        # If warnings: Build "Warnings (stale bot processes):" with elapsed/threshold
        warnings = validation_results["warnings"]
        if warnings:
            lines.append(f"  Warnings (stale bot processes): {len(warnings)}")
            for warning in warnings:
                issue_num = warning["issue"]
                label = warning["label"]
                elapsed = warning["elapsed"]
                threshold = warning["threshold"]
                lines.append(
                    f"    - Issue #{issue_num}: {label} for "
                    f"{elapsed} minutes (threshold: {threshold})"
                )

    return "\n".join(lines)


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
        if name.startswith("status-") and name not in target_names:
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


def execute_define_labels(args: argparse.Namespace) -> int:
    """Execute the define-labels command.

    This command performs three operations:
    1. Sync workflow labels to the GitHub repository
    2. Initialize issues without status labels (assign 'created' label)
    3. Validate issues for errors (multiple labels) and warnings (stale processes)

    Args:
        args: Parsed command line arguments with:
            - project_dir: Optional project directory path
            - dry_run: Preview mode flag

    Returns:
        Exit code:
        - 0: Success (no errors or warnings)
        - 1: Errors found (issues with multiple status labels)
        - 2: Warnings only (stale bot processes detected, no errors)

    Raises:
        ValueError: If the configuration file is not found or contains invalid JSON.
    """
    try:
        logger.info("Starting define-labels command execution")

        # Resolve project directory with validation
        project_dir = resolve_project_dir(args.project_dir)

        logger.info(f"Project directory: {project_dir}")

        # --all expansion
        init = getattr(args, "init", False) or getattr(args, "all", False)
        validate = getattr(args, "validate", False) or getattr(args, "all", False)
        gen_actions = getattr(args, "generate_github_actions", False) or getattr(
            args, "all", False
        )

        # Load labels from JSON config using shared module
        try:
            config_path = get_labels_config_path()
            labels_config = load_labels_config(config_path)
        except FileNotFoundError as exc:
            raise ValueError(f"Configuration file not found: {exc}") from exc
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in configuration file: {e}") from e

        # Config validation — always runs
        validate_labels_config(labels_config)

        # Extract workflow labels and convert to tuple format for GitHub API
        workflow_labels = [
            (label["name"], label["color"], label["description"])
            for label in labels_config["workflow_labels"]
        ]

        # Log dry-run mode status
        dry_run = getattr(args, "dry_run", False)
        if dry_run:
            logger.info("DRY RUN MODE: Changes will be previewed only")

        # Apply labels; create-only = ignore + hub labels
        ignore_labels = [
            (label["name"], label["color"], label["description"])
            for section in ("ignore_labels", "hub_labels")
            for label in labels_config.get(section, [])
        ]
        label_changes = apply_labels(
            project_dir, workflow_labels, dry_run=dry_run, ignore_labels=ignore_labels
        )

        # Find default label from config
        default_label = next(
            (
                label
                for label in labels_config["workflow_labels"]
                if label.get("default")
            ),
            None,
        )
        if default_label is None:
            raise ValueError("No label with 'default: true' found in labels config")
        created_label_name = default_label["name"]

        # Build label lookups for initialization and validation
        label_lookups = build_label_lookups(labels_config)
        workflow_label_names = label_lookups["all_names"]

        # Initialize validation results
        validation: ValidationResults = {
            "initialized": [],
            "errors": [],
            "warnings": [],
        }

        # Gate IssueManager — only create when init or validate is set
        if init or validate:
            issue_manager = IssueManager(project_dir)
            issues = issue_manager.list_issues(
                state="open", include_pull_requests=False
            )

            if init:
                # Initialize issues without status labels
                initialized = initialize_issues(
                    issues,
                    workflow_label_names,
                    created_label_name,
                    issue_manager,
                    dry_run=dry_run,
                )
                validation["initialized"] = initialized

            if validate:
                # Validate issues for errors and warnings
                issue_validation = validate_issues(
                    issues, labels_config, issue_manager, dry_run=dry_run
                )
                validation["errors"] = issue_validation["errors"]
                validation["warnings"] = issue_validation["warnings"]

        # Generate GitHub Action workflow files if requested
        if gen_actions:
            written = write_github_actions(project_dir, labels_config, dry_run=dry_run)
            for path in written:
                logger.info("Wrote workflow: %s", path)

        # Format and print summary
        repo_url = ""  # Reserved for future use
        summary = format_validation_summary(
            label_changes,
            validation,
            repo_url,
            init_requested=init,
            validate_requested=validate,
            gen_actions_requested=gen_actions,
        )
        print(summary)

        # Log completion
        logger.info("Label operation completed successfully")

        # Return exit code based on validation results
        if validation["errors"]:
            return 1
        elif validation["warnings"]:
            return 2
        return 0

    except ValueError as e:
        logger.error("%s", e)
        return 1

    except RuntimeError as e:
        logger.error("%s", e)
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return 1
