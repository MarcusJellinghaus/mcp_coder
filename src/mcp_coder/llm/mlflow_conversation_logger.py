"""Two-phase MLflow conversation logging context manager.

Provides a context manager that wraps LLM calls with automatic MLflow logging:
- Phase 1 (before yield): starts run, logs prompt and step params artifacts
  (survive timeout/kill)
- Phase 2 (finally): logs response, metrics, artifacts, ends run
"""

import json
import logging
import os
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ..mcp_workspace_git import (
    extract_issue_number_from_branch,
    get_repository_identifier,
)
from .mlflow_logger import get_mlflow_logger, step_params
from .run_context import get_workflow

logger = logging.getLogger(__name__)

__all__ = ["mlflow_conversation", "utc_timestamp"]

# Run tag -> Jenkins environment variable. A fixed list, never an env dump.
_CI_ENV_TAGS = {
    "ci.job_name": "JOB_NAME",
    "ci.build_number": "BUILD_NUMBER",
    "ci.build_url": "BUILD_URL",
    "ci.executor": "EXECUTOR_NUMBER",
}


def utc_timestamp() -> str:
    """Return the current time as aware UTC in ISO 8601.

    Returns:
        E.g. ``2026-12-13T09:00:00.123456+00:00``.
    """
    return datetime.now(UTC).isoformat()


def _mcp_coder_version() -> str:
    """Return the installed mcp-coder version.

    Read from the distribution metadata: ``from mcp_coder import __version__``
    would import the package root, which imports ``llm`` (import cycle).
    """
    try:
        return version("mcp-coder")
    except PackageNotFoundError:
        return "0.0.0.dev0+unknown"


def _run_tags(metadata: dict[str, Any]) -> dict[str, str]:
    """Build the tags for a new MLflow run.

    Args:
        metadata: Conversation metadata (``branch_name``, ``working_directory``,
            ``workflow``).

    Returns:
        Tag dict with string values; missing or empty values are dropped.
        ``ci.*`` tags appear only when the Jenkins variables are set.
    """
    branch = metadata.get("branch_name")
    workdir = metadata.get("working_directory")
    repo = get_repository_identifier(Path(workdir)) if workdir else None
    issue = extract_issue_number_from_branch(branch) if branch else None
    tags: dict[str, Any] = {
        "workflow": metadata.get("workflow"),
        "repo": repo.full_name if repo else None,
        "issue_number": str(issue) if issue is not None else None,
        "branch_name": branch,
        "mcp_coder_version": _mcp_coder_version(),
    }
    tags.update({tag: os.environ.get(var) for tag, var in _CI_ENV_TAGS.items()})
    return {key: str(value) for key, value in tags.items() if value}


def _archived_stream_url(stream_file: str | None) -> str | None:
    """Return the Jenkins artifact URL of a stream file.

    Jenkins archives files relative to ``WORKSPACE``, so the URL is
    ``<BUILD_URL>artifact/<path relative to WORKSPACE>``. Path parts are
    compared resolved and case-folded so that the match works on Windows
    executors (case-insensitive) and Linux alike.

    Args:
        stream_file: Local path of the NDJSON stream file, or None.

    Returns:
        The artifact URL, or None when ``BUILD_URL`` / ``WORKSPACE`` are unset,
        there is no stream file, or the file lies outside ``WORKSPACE``.
        Never raises, also for a value that is not a string.
    """
    build_url = os.environ.get("BUILD_URL")
    workspace = os.environ.get("WORKSPACE")
    if not (isinstance(stream_file, str) and stream_file and build_url and workspace):
        return None
    try:
        file_parts = Path(stream_file).resolve().parts
        ws_parts = Path(workspace).resolve().parts
    except (OSError, ValueError):
        return None
    n = len(ws_parts)
    if len(file_parts) <= n or [p.casefold() for p in file_parts[:n]] != [
        p.casefold() for p in ws_parts
    ]:
        return None
    # Jenkins' BUILD_URL ends with "/"
    return f"{build_url}artifact/{quote('/'.join(file_parts[n:]))}"


def _step_status(result: dict[str, Any]) -> str:
    """Return how the step ended: ``finished``, ``failed`` or ``killed``."""
    if result["response_data"]:
        return "finished"
    if result["error"]:
        return "failed"
    return "killed"


def _raw_response(response_data: dict[str, Any] | None) -> dict[str, Any]:
    """Return the response's ``raw_response`` dict, or ``{}`` if absent or not a dict."""
    raw = (response_data or {}).get("raw_response")
    return raw if isinstance(raw, dict) else {}


def _raw_stream_file(raw: dict[str, Any]) -> str | None:
    """Return ``raw["stream_file"]`` when it is a non-empty string, else None."""
    value = raw.get("stream_file")
    return value if isinstance(value, str) and value else None


@contextmanager
def mlflow_conversation(
    prompt: str,
    provider: str,
    session_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Generator[dict[str, Any], None, None]:
    """Context manager for two-phase MLflow conversation logging.

    Args:
        prompt: The user prompt text.
        provider: LLM provider name (e.g. "claude", "langchain").
        session_id: Optional session ID for run reuse.
        metadata: Optional metadata dict to log with the conversation.

    Yields:
        Mutable dict with keys ``response_data``, ``error`` and
        ``on_stream_file``. Caller should set ``result["response_data"]``
        after the LLM call. ``on_stream_file(path)`` records the stream file
        path in the step params at once (survives a hard kill); it never
        raises and is a no-op when MLflow is disabled.
    """
    mlflow_logger = get_mlflow_logger()

    if not mlflow_logger._is_enabled():  # noqa: SLF001
        yield {
            "response_data": None,
            "error": None,
            "on_stream_file": lambda _path: None,
        }
        return

    # Copy: the caller's dict stays untouched; an explicit workflow wins
    metadata = {**(metadata or {})}
    metadata.setdefault("workflow", get_workflow())
    # A caller that ran the LLM before entering passes its own start
    if "started_at" not in metadata:
        metadata["started_at"] = utc_timestamp()

    # Phase 1: persist prompt and step params immediately (survives timeout/kill)
    is_resuming = session_id is not None and mlflow_logger.has_session(session_id)
    run_name = f"{provider}_{'resuming' if is_resuming else 'new'}"
    tags = {"provider": provider}
    if not is_resuming:  # start_run ignores tags when resuming
        try:
            tags.update(_run_tags(metadata))
        except Exception:  # pylint: disable=broad-exception-caught
            # A failed lookup (e.g. git remote) must never break the LLM call
            logger.warning("Computing MLflow run tags failed", exc_info=True)
    mlflow_logger.start_run(session_id=session_id, run_name=run_name, tags=tags)
    step = mlflow_logger.current_step()
    mlflow_logger.log_artifact(prompt, f"step_{step}_prompt.txt")

    def write_params() -> None:
        # Uses the phase-1 step: log_error_metrics advances the step counter
        mlflow_logger.log_artifact(
            json.dumps(step_params(prompt, metadata, provider), indent=2, default=str),
            f"step_{step}_all_params.json",
        )

    write_params()

    def on_stream_file(path: str) -> None:
        try:
            metadata["stream_file"] = path
            write_params()
        except Exception:  # pylint: disable=broad-exception-caught
            # Recording the path must never break the LLM call
            logger.warning("Recording the stream file failed", exc_info=True)

    result: dict[str, Any] = {
        "response_data": None,
        "error": None,
        "on_stream_file": on_stream_file,
    }
    try:
        yield result
    except Exception as exc:
        result["error"] = exc
        raise
    finally:
        # Phase 2: log response or error, end run
        ended_at = utc_timestamp()
        try:
            metadata["ended_at"] = ended_at
            status = _step_status(result)
            metadata["status"] = status
            raw = _raw_response(result["response_data"])
            if metadata.get("stream_file") is None:
                # Callers without the callback (prompt command); only a
                # finished step has a raw_response
                metadata["stream_file"] = _raw_stream_file(raw)
            metadata["stream_file_url"] = _archived_stream_url(metadata["stream_file"])
            if status == "finished":
                mlflow_logger.log_conversation(
                    prompt, result["response_data"], metadata
                )
                # Log tool trace artifact if present (any provider that emits tool events)
                tool_trace = raw.get("tool_trace")
                if tool_trace:
                    mlflow_logger.log_artifact(
                        json.dumps(tool_trace, indent=2, default=str),
                        f"step_{step}_tool_trace.json",
                    )
                response_sid = result["response_data"].get("session_id")
                mlflow_logger.end_run("FINISHED", session_id=response_sid)
            else:
                write_params()
                if status == "failed":
                    mlflow_logger.log_error_metrics(result["error"])
                    mlflow_logger.end_run("FAILED", session_id=session_id)
                else:
                    mlflow_logger.end_run("KILLED", session_id=session_id)
        except Exception as exc:
            logger.warning("Phase 2 MLflow logging failed: %s", exc, exc_info=True)
