"""Session file discovery and retrieval functionality.

This module provides functions for finding session files on the filesystem,
particularly for identifying the most recent session for continuation.
"""

import glob
import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from ...utils.log_utils import OUTPUT
from .session_storage import RESPONSES_SUBDIR

logger = logging.getLogger(__name__)

__all__ = [
    "find_latest_session",
]


def _read_provider(file_path: str) -> str | None:
    """Return ``response_data.provider`` of a stored response file.

    Args:
        file_path: Path to a stored response file

    Returns:
        The provider name, or None when the file cannot be read as JSON or
        has no string ``response_data.provider``.
    """
    data: Any
    try:
        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        logger.debug("Cannot read response file %s: %s", file_path, e)
        return None

    response_data = data.get("response_data") if isinstance(data, dict) else None
    provider = (
        response_data.get("provider") if isinstance(response_data, dict) else None
    )
    if not isinstance(provider, str):
        logger.debug("No response_data.provider in %s", file_path)
        return None
    return provider


def _valid_response_files(responses_dir: str) -> list[str]:
    """Return response files whose names carry a valid ISO timestamp.

    Args:
        responses_dir: Folder with stored response files

    Returns:
        Paths of files named response_YYYY-MM-DDTHH-MM-SS.json, unsorted.
    """
    pattern = os.path.join(responses_dir, "response_*.json")
    timestamp_pattern = r"^response_(\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2})\.json$"

    valid_files = []
    for file_path in glob.glob(pattern):
        filename = os.path.basename(file_path)
        match = re.match(timestamp_pattern, filename)
        if not match:
            logger.debug("Skipping invalid filename format: %s", filename)
            continue
        try:
            datetime.strptime(match.group(1), "%Y-%m-%dT%H-%M-%S")
        except ValueError:
            logger.debug("Invalid timestamp in filename: %s", filename)
            continue
        valid_files.append(file_path)
    return valid_files


def find_latest_session(project_dir: str | Path, provider: str) -> str | None:
    """Find the newest stored response of *provider* in *project_dir*.

    Reads the timestamp-named files in <project_dir>/.mcp-coder/responses
    newest first and returns the first whose ``response_data.provider`` is
    *provider*. That file is returned even when it has no session id, so the
    caller can warn instead of resuming an older conversation.

    Args:
        project_dir: Project folder whose stored responses are searched
        provider: LLM provider the response must come from

    Returns:
        Path to the newest matching response file, or None if none found

    Example:
        >>> path = find_latest_session("/repo", "claude")
        >>> print(path)
        /repo/.mcp-coder/responses/response_2025-10-02T14-30-00.json
    """
    responses_dir = os.path.join(project_dir, RESPONSES_SUBDIR)
    logger.debug("Searching for %s response files in: %s", provider, responses_dir)

    # Lexicographic order of ISO timestamps is chronological order
    for file_path in sorted(_valid_response_files(responses_dir), reverse=True):
        if _read_provider(file_path) == provider:
            logger.log(
                OUTPUT,
                "Continuing from previous session: %s",
                os.path.basename(file_path),
            )
            return file_path

    logger.debug("No %s response file in %s", provider, responses_dir)
    return None
