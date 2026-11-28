"""The setup record ``.mcp-coder/setup.json``.

A successful ``mcp-coder setup`` writes one entry per step: a hash of the step
definition and a hash of each of its input files. ``_snapshot`` is the only
place that builds this content, so the record and a later comparison against
the project cannot drift apart.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from ..mcp_workspace_git import git_check_ignore, is_git_repository
from ..utils.setup_config import SetupConfig, SetupStep

logger = logging.getLogger(__name__)

# Also the gitignore probe path: a path inside the folder, because a
# "/.mcp-coder/*" rule does not match the folder itself.
RECORD_PATH = ".mcp-coder/setup.json"
_NOT_IGNORED = "No paths are ignored."  # git_check_ignore's "none" output
_PYTHON_INPUTS = ("pyproject.toml", "uv.lock")
_ABSENT = "absent"


def step_hash(step: SetupStep, skip_overrides: bool) -> str:
    """Hash the parts of a step definition that change what setup does.

    ``name`` and ``timeout`` are left out: renaming a step or changing its
    timeout does not make an existing setup outdated.

    Args:
        step: The setup step.
        skip_overrides: The ``--skip-overrides`` flag; part of the hash of the
            ``python`` built-in only, the one step it affects.

    Returns:
        The SHA-256 hex digest of the canonical JSON of the definition.
    """
    data: dict[str, Any] = {
        "argv": list(step.argv) if step.argv is not None else None,
        "builtin": step.builtin,
        "inputs": list(step.inputs),
        "check": list(step.check) if step.check is not None else None,
    }
    if step.builtin == "python":
        data["skip_overrides"] = skip_overrides
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def step_inputs(step: SetupStep) -> tuple[str, ...]:
    """Return the input files of a step, relative to the project root.

    Args:
        step: The setup step.

    Returns:
        ``pyproject.toml`` and ``uv.lock`` for the ``python`` built-in, else
        the step's declared ``inputs``.
    """
    if step.builtin == "python":
        return _PYTHON_INPUTS
    return step.inputs


def input_hash(path: Path) -> str:
    """Hash one input file.

    Args:
        path: The file.

    Returns:
        The SHA-256 hex digest of the file's bytes, or ``"absent"`` when the
        path is not a regular file or cannot be read.
    """
    try:
        if not path.is_file():
            return _ABSENT
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return _ABSENT


def _snapshot(
    config: SetupConfig, project_dir: Path, skip_overrides: bool
) -> list[dict[str, Any]]:
    """Build the record entries for the project as it is now.

    Args:
        config: The setup configuration.
        project_dir: Project root the input paths are relative to.
        skip_overrides: The ``--skip-overrides`` flag of the setup run.

    Returns:
        One ``{"hash": ..., "inputs": {path: hash}}`` entry per step.
    """
    return [
        {
            "hash": step_hash(step, skip_overrides),
            "inputs": {
                path: input_hash(project_dir / path) for path in step_inputs(step)
            },
        }
        for step in config.steps
    ]


def _is_entry(entry: Any) -> bool:
    """Return True for a ``{"hash": str, "inputs": dict}`` record entry."""
    return (
        isinstance(entry, dict)
        and isinstance(entry.get("hash"), str)
        and isinstance(entry.get("inputs"), dict)
    )


def read_record(project_dir: Path) -> list[dict[str, Any]] | None:
    """Read the setup record.

    Args:
        project_dir: Project root.

    Returns:
        The record's step entries, or None when the record is missing,
        unreadable or not shaped like a record.
    """
    try:
        data = json.loads((project_dir / RECORD_PATH).read_text(encoding="utf-8"))
        steps = data["steps"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(steps, list) or not all(_is_entry(entry) for entry in steps):
        return None
    return steps


def _record_ignored(project_dir: Path) -> bool:
    """Return True when the record path is gitignored, or there is no git repo.

    Args:
        project_dir: Project root.

    Returns:
        False when the path is not ignored or the probe failed (logged).
    """
    if not is_git_repository(project_dir):
        return True
    try:
        output = git_check_ignore(project_dir, pathspec=[RECORD_PATH])
    # Any probe failure (git missing, odd repo state) must only skip the
    # record, never fail a setup whose steps all passed.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Could not check that %s is gitignored: %s; no setup record written",
            RECORD_PATH,
            exc,
        )
        return False
    if output.strip() == _NOT_IGNORED:
        logger.warning("%s is not gitignored; no setup record written", RECORD_PATH)
        return False
    return True


def write_record(project_dir: Path, config: SetupConfig, skip_overrides: bool) -> None:
    """Write the setup record for the project as it is now.

    Not written, with a warning, when the record path is not gitignored, the
    gitignore probe fails, or the file cannot be written.

    Args:
        project_dir: Project root.
        config: The setup configuration that was run.
        skip_overrides: The ``--skip-overrides`` flag of the setup run.
    """
    if not _record_ignored(project_dir):
        return
    path = project_dir / RECORD_PATH
    record = {"steps": _snapshot(config, project_dir, skip_overrides)}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not write setup record %s: %s", path, exc)
