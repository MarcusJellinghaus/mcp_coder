"""Repository cleanup for the create-pr workflow (pr_info/ and profiler output).

Must not import ``create_pr.core``.
"""

import logging
import shutil
from pathlib import Path

logger = logging.getLogger(__name__)


def delete_pr_info_directory(project_dir: Path) -> bool:
    """Delete the entire pr_info/ directory and all its contents.

    Args:
        project_dir: Path to the project root directory

    Returns:
        True if successful or directory doesn't exist, False on error
    """
    pr_info_dir = project_dir / "pr_info"

    # If directory doesn't exist, consider it success (no-op)
    if not pr_info_dir.exists():
        logger.info(f"Directory {pr_info_dir} does not exist - nothing to delete")
        return True

    try:
        # Remove the entire directory tree
        shutil.rmtree(pr_info_dir)
        logger.info(f"Successfully deleted directory: {pr_info_dir}")
        return True

    except PermissionError as e:
        logger.error(f"Permission error deleting {pr_info_dir}: {e}")
        return False
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error deleting {pr_info_dir}: {e}")
        return False


def clean_profiler_output(project_dir: Path) -> bool:
    """Clean up profiler output files from docs/tests/performance_data/prof/ directory.

    Removes all files from the profiler output directory while keeping the directory itself.
    This prevents temporary profiler output from being included in pull requests.

    Args:
        project_dir: Path to the project root directory

    Returns:
        True if successful or directory doesn't exist, False on error
    """
    prof_dir = project_dir / "docs" / "tests" / "performance_data" / "prof"

    # If directory doesn't exist, consider it success (no-op)
    if not prof_dir.exists():
        logger.info(f"Directory {prof_dir} does not exist - nothing to clean")
        return True

    try:
        # Remove all files in the directory
        file_count = 0
        for file_path in prof_dir.iterdir():
            if file_path.is_file():
                file_path.unlink()
                file_count += 1

        if file_count > 0:
            logger.info(f"Successfully deleted {file_count} file(s) from {prof_dir}")
        else:
            logger.info(f"Directory {prof_dir} is already empty")
        return True

    except PermissionError as e:
        logger.error(f"Permission error cleaning {prof_dir}: {e}")
        return False
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error cleaning {prof_dir}: {e}")
        return False


def cleanup_repository(project_dir: Path) -> bool:
    """Clean up repository by deleting pr_info/ directory and profiler output.

    Args:
        project_dir: Path to project directory

    Returns:
        True if all cleanup operations succeed, False otherwise
    """
    logger.info("Cleaning up repository...")
    success = True

    # Delete entire pr_info/ directory
    logger.info("Deleting pr_info/ directory...")
    if not delete_pr_info_directory(project_dir):
        logger.error("Failed to delete pr_info directory")
        success = False

    # Clean profiler output (outside pr_info/)
    logger.info("Cleaning profiler output files...")
    if not clean_profiler_output(project_dir):
        logger.error("Failed to clean profiler output")
        success = False

    if success:
        logger.info("Repository cleanup completed successfully")
    else:
        logger.error("Repository cleanup completed with errors")

    return success
