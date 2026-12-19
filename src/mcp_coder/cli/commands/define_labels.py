"""Define labels CLI command implementation.

This module provides the CLI command interface for defining and applying
workflow status labels to a GitHub repository. Create-only labels (ignore +
hub labels) are only created when missing; never updated or deleted.
"""

import argparse
import json
import logging

from ...config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
    validate_labels_config,
)
from ...mcp_workspace_github import IssueManager
from ...utils.repo_config import get_repo_flag
from ...workflows.utils import resolve_project_dir
from ..shared_args import add_project_dir_arg
from .define_labels_actions import write_github_actions
from .define_labels_sync import apply_labels
from .define_labels_validation import (
    ValidationResults,
    initialize_issues,
    validate_issues,
)

logger = logging.getLogger(__name__)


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
            written = write_github_actions(
                project_dir,
                labels_config,
                dry_run=dry_run,
                issue_conversation=get_repo_flag(project_dir, "issue_conversation"),
            )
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


def configure_define_labels(parser: argparse.ArgumentParser) -> None:
    """Add the gh-tool define-labels command's arguments."""
    parser.description = (
        "Sync workflow and ignore label definitions to a GitHub repository."
    )
    parser.epilog = """Operations (always):
  - Validate labels config (default label, promotes_to targets)
  - Create, update, and delete status-* label definitions from config
  - Create missing ignore labels (Epic, blocked, wait); existing
    ones are never overwritten

With --init:
  - Assign the default label to open issues without a status label

With --validate:
  - Check all open issues for errors (multiple status labels)
    and warnings (stale bot processes)

With --generate-github-actions:
  - Write label-new-issues.yml and approve-command.yml
    to {project_dir}/.github/workflows/
  - Also write analyse-command.yml (/analyse and /analyse_auto)
    when issue_conversation is on for the repository in config.toml

With --all:
  - Run all optional operations (--init --validate --generate-github-actions)"""
    add_project_dir_arg(parser, help="Project directory. Default: current directory")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without applying them",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Assign the default label to open issues without a status label",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Check all open issues for errors and warnings",
    )
    parser.add_argument(
        "--generate-github-actions",
        action="store_true",
        help=(
            "Write label-new-issues.yml and approve-command.yml to "
            ".github/workflows/; also analyse-command.yml (/analyse and "
            "/analyse_auto) when issue_conversation is on for the repository"
        ),
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Enable all optional operations (--init --validate --generate-github-actions)",
    )
