"""Session storage and retrieval functionality.

This module provides functions for storing and loading LLM session data
to/from the filesystem for conversation continuity.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from ...utils.user_app_data import get_user_app_data_dir
from ..types import LLMResponseDict

logger = logging.getLogger(__name__)

__all__ = [
    "store_session",
    "extract_session_id",
    "extract_langchain_session_id",
    "store_langchain_history",
    "load_langchain_history",
    "langchain_history_exists",
    "require_langchain_history",
    "RESPONSES_SUBDIR",
]

RESPONSES_SUBDIR = ".mcp-coder/responses"
"""Folder for stored responses, relative to the project (or cwd)."""


def store_session(
    response_data: LLMResponseDict,
    prompt: str,
    store_path: str | None = None,
    step_name: str | None = None,
    branch_name: str | None = None,
    log_file_path: str | None = None,
    project_dir: str | Path | None = None,
) -> str:
    """Store complete session data to .mcp-coder/responses/ directory.

    Args:
        response_data: Response dictionary from prompt_llm()
        prompt: Original user prompt
        store_path: Optional custom path for storage directory; wins over
            project_dir for the folder
        step_name: Optional step name; if provided, filename uses {timestamp}_{step_name}.json
        branch_name: Optional branch name added to metadata
        log_file_path: Optional event-log JSONL path added to metadata
        project_dir: Optional project folder. Without store_path the file goes
            to <project_dir>/.mcp-coder/responses; it is also recorded as
            metadata.working_directory. Without it, the folder is relative to
            the current directory and working_directory is os.getcwd().

    Returns:
        File path of stored session for potential user reference

    Example:
        >>> data = {"text": "Hello", "session_info": {"session_id": "abc"}}
        >>> path = store_session(data, "What is Python?")
        >>> print(path)
        .mcp-coder/responses/response_2025-10-02T14-30-00.json
    """
    # Determine storage directory
    if store_path is not None:
        storage_dir = store_path
    elif project_dir is not None:
        storage_dir = os.path.join(project_dir, RESPONSES_SUBDIR)
    else:
        storage_dir = RESPONSES_SUBDIR
    working_directory = str(project_dir) if project_dir is not None else os.getcwd()

    # Create storage directory if it doesn't exist
    os.makedirs(storage_dir, exist_ok=True)

    # Generate timestamp-based filename
    timestamp = datetime.now().isoformat().replace(":", "-").split(".")[0]
    if step_name:
        filename = f"{timestamp}_{step_name}.json"
    else:
        filename = f"response_{timestamp}.json"
    file_path = os.path.join(storage_dir, filename)

    # Extract model from LLMResponseDict (with fallback for test data)
    raw_response = response_data.get("raw_response", {})
    session_info = raw_response.get("session_info")
    model = (
        session_info.get("model") if isinstance(session_info, dict) else None
    ) or response_data.get("provider", "unknown")

    metadata: dict[str, Any] = {
        "timestamp": datetime.now().isoformat() + "Z",
        "working_directory": working_directory,
        "model": model,
    }
    if branch_name is not None:
        metadata["branch_name"] = branch_name
    if step_name is not None:
        metadata["step_name"] = step_name
    if log_file_path is not None:
        metadata["log_file_path"] = log_file_path

    # Create complete session JSON structure
    session_data = {
        "prompt": prompt,
        "response_data": response_data,
        "metadata": metadata,
    }

    # Write JSON file
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(session_data, f, indent=2, default=str)

    return file_path


def extract_session_id(file_path: str) -> str | None:
    """Extract session_id from a stored response file.

    Args:
        file_path: Path to the stored session JSON file

    Returns:
        Session ID string if found, None otherwise

    Example:
        >>> session_id = extract_session_id(".mcp-coder/responses/response_123.json")
        >>> print(session_id)
        '550e8400-e29b-41d4-a716-446655440000'
    """
    logger.info("Extracting session_id from: %s", file_path)

    try:
        # Check if file exists
        if not os.path.exists(file_path):
            logger.warning("Response file not found: %s", file_path)
            return None

        # Read and parse JSON file
        with open(file_path, encoding="utf-8") as f:
            session_data = json.load(f)

        # Extract session_id from LLMResponseDict format: response_data.session_id
        session_id: str | None = session_data.get("response_data", {}).get("session_id")
        if session_id and isinstance(session_id, str):
            logger.debug("Found session_id in response_data: %s", session_id)
            return session_id

        logger.warning("No session_id found in file: %s", file_path)
        return None

    except json.JSONDecodeError as e:
        logger.error("Invalid JSON in file %s: %s", file_path, e)
        return None
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error("Error reading session file %s: %s", file_path, e)
        return None


def _langchain_session_path(
    session_id: str,
    base_dir: str | None = None,
) -> Path:
    """Return Path for a session's history JSON file.

    Default: ~/.mcp_coder/sessions/langchain/{session_id}.json

    Args:
        session_id: Unique session identifier
        base_dir: Optional custom base directory for session files

    Returns:
        Path to the session history JSON file.
    """
    root = (
        Path(base_dir)
        if base_dir
        else get_user_app_data_dir("mcp_coder") / "sessions" / "langchain"
    )
    return root / f"{session_id}.json"


def extract_langchain_session_id(file_path: str) -> str | None:
    """Extract a LangChain session ID from a stored response or history file.

    A stored response (a JSON object with ``response_data``) carries the id
    inside it, so its file name says nothing about the session. Every other
    file - a LangChain history file named {uuid}.json, another JSON value, an
    unreadable or missing file - yields the file name stem. The fallbacks log
    at DEBUG only: a stem is a valid answer, not an error.

    Args:
        file_path: Path to a stored response or a LangChain history file

    Returns:
        The session id of a stored response, None for a stored response
        without one, otherwise the file name stem.

    Example:
        >>> extract_langchain_session_id("/path/to/abc-def-123.json")
        'abc-def-123'
    """
    data: Any
    try:
        data = json.loads(Path(file_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        logger.debug("Cannot read %s as JSON, using file name: %s", file_path, e)
        data = None

    if isinstance(data, dict) and "response_data" in data:
        response_data = data["response_data"]
        session_id = (
            response_data.get("session_id") if isinstance(response_data, dict) else None
        )
        return session_id if isinstance(session_id, str) and session_id else None

    return Path(file_path.replace("\\", "/")).stem


def store_langchain_history(
    session_id: str,
    messages: list[dict[str, Any]],
    base_dir: str | None = None,
) -> str:
    """Persist message history to disk.

    Returns:
        The file path written.
    """
    path = _langchain_session_path(session_id, base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(messages, indent=2), encoding="utf-8")
    return str(path)


def load_langchain_history(
    session_id: str,
    base_dir: str | None = None,
) -> list[dict[str, Any]]:
    """Load message history from disk.

    Returns:
        List of message dicts, or empty list if no file exists.
    """
    path = _langchain_session_path(session_id, base_dir)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def langchain_history_exists(
    session_id: str,
    base_dir: str | None = None,
) -> bool:
    """Report whether *session_id* has a history file on disk.

    A session id is only resumable once its history file exists, so producers
    of a session id use this to decide whether to hand it back to a caller
    that may chain it into a later turn.

    Args:
        session_id: Session identifier to check.
        base_dir: Optional custom base directory for session files.
            Production never passes this; tests use it to point at a tmp dir.

    Returns:
        True if a history file exists for *session_id*, False otherwise.
    """
    return _langchain_session_path(session_id, base_dir).exists()


def require_langchain_history(
    session_id: str,
    base_dir: str | None = None,
) -> None:
    """Raise when *session_id* has no history file on disk.

    Guards an explicitly requested session resume. Without this check a
    missing history file is indistinguishable from an empty conversation:
    load_langchain_history() returns [] either way, so the resume would
    silently answer from a blank conversation.

    Args:
        session_id: Session identifier the caller asked to resume.
        base_dir: Optional custom base directory for session files.
            Production never passes this; tests use it to point at a tmp dir.

    Raises:
        ValueError: If no history file exists for *session_id*. The message
            names the requested id and the expected path, so a resume from a
            copied file elsewhere is not misreported as a non-existent id.
    """
    path = _langchain_session_path(session_id, base_dir)
    if path.exists():
        return
    raise ValueError(
        f"Session {session_id!r} has no langchain history. "
        f"Expected history file: {path}"
    )
