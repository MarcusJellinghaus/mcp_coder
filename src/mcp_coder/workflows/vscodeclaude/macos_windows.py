"""Window detection on macOS: silent check of open files and ``code --status``.

Both stages answer "can't tell" rather than "no window" when something is
unreadable or unknown, because "no window" lets a session be deleted.

The answers of ``code --status`` and failed actions are remembered in memory
only, per session folder, so VS Code is not asked again and again.
"""

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

import psutil

from mcp_coder.utils.subprocess_runner import (
    CommandOptions,
    execute_subprocess,
    prepare_env,
)

from .types import WindowCheck

logger = logging.getLogger(__name__)

_CODE_PROCESS_NAME = "Code"
_STATUS_TIMEOUT_SECONDS = 10
# ``code`` passes its environment on as process arguments, visible to everyone.
_STATUS_ENV_KEEP = ("PATH", "HOME")
# Greedy up to the last ")": window titles can contain parentheses.
_WINDOW_LINE = re.compile(r"^\|[ \t]*Window \((.*)\)", re.MULTILINE)
_PROCESS_LIST_HEADER = re.compile(
    r"^CPU %[ \t]+Mem MB[ \t]+PID[ \t]+Process\b", re.MULTILINE
)


@dataclass(frozen=True)
class OpenWorkspaces:
    """What VS Code holds open, according to its open files."""

    targets: frozenset[str]  # resolved, casefolded paths
    complete: bool  # False: something could not be read or identified
    code_app: Path | None  # ".../Visual Studio Code.app"


@dataclass(frozen=True)
class CodeStatus:
    """The parts of ``code --status`` output that are read."""

    window_titles: tuple[str, ...]
    has_process_list: bool


class Answer(StrEnum):
    """What is remembered about a session folder."""

    LISTED = "listed"  # its window was listed
    CANT_TELL = "cant_tell"
    FAILED = "failed"  # a delete or restart failed


ASK_AGAIN_SECONDS = 1800.0
"""Age at which "can't tell" and "failed" expire and "listed" is asked again."""

_memory: dict[str, tuple[Answer, float]] = {}  # folder -> (answer, monotonic time)


def recall(folder: str) -> tuple[Answer, float] | None:
    """Return what is remembered about a folder.

    "Listed" never expires: the window counts as open until VS Code says
    otherwise.

    Returns:
        ``(answer, age in seconds)``, or None when nothing is remembered.
    """
    entry = _memory.get(folder)
    if entry is None:
        return None
    answer, at = entry
    age = time.monotonic() - at
    if answer != Answer.LISTED and age >= ASK_AGAIN_SECONDS:
        forget(folder)
        return None
    return answer, age


def remember(folder: str, answer: Answer) -> None:
    """Remember an answer for a folder, replacing any earlier one."""
    _memory[folder] = (answer, time.monotonic())


def forget(folder: str) -> None:
    """Drop whatever is remembered about a folder."""
    _memory.pop(folder, None)


def clear_window_memory() -> None:
    """Drop everything remembered."""
    _memory.clear()


def _comparable(path: str | Path) -> str:
    return os.path.realpath(path).casefold()


def _is_workspace_database(path: Path) -> bool:
    """Whether ``path`` is the database of one window's workspace.

    Ids of empty windows are numeric and are not workspaces.

    Returns:
        True for ``Code/User/workspaceStorage/<hex id>/state.vscdb``.
    """
    storage_id = path.parent.name
    return (
        path.name == "state.vscdb"
        and path.parts[-5:-2] == ("Code", "User", "workspaceStorage")
        and not storage_id.isdigit()
        and all(char in "0123456789abcdefABCDEF" for char in storage_id)
    )


def _workspace_uri(database: Path) -> str | None:
    """Read which workspace file or folder a storage entry belongs to.

    Returns:
        The URI from ``workspace.json``, or None when it can't be determined.
    """
    try:
        data = json.loads(
            database.with_name("workspace.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    uri = data.get("workspace") or data.get("folder")
    return uri if isinstance(uri, str) else None


def _app_bundle(proc: psutil.Process) -> Path | None:
    try:
        exe = Path(proc.exe())
    except (psutil.Error, OSError):
        return None
    return next((parent for parent in exe.parents if parent.suffix == ".app"), None)


def scan_open_workspaces() -> OpenWorkspaces:
    """Find the workspaces whose database a ``Code`` process holds open.

    A database stays open after its window is closed, until VS Code quits.

    Returns:
        The open workspaces; incomplete when a process or entry is unreadable.
    """
    targets: set[str] = set()
    complete = True
    code_app: Path | None = None
    for proc in psutil.process_iter(["name"]):
        if proc.info["name"] != _CODE_PROCESS_NAME:
            continue
        try:
            files = proc.open_files()
        except psutil.NoSuchProcess:
            continue
        except (psutil.AccessDenied, OSError):
            complete = False
            continue
        code_app = code_app or _app_bundle(proc)
        for database in (Path(f.path) for f in files):
            if not _is_workspace_database(database):
                continue
            uri = _workspace_uri(database)
            if uri is None:
                complete = False
                continue
            parts = urlsplit(uri)
            if parts.scheme == "file":
                targets.add(_comparable(url2pathname(parts.path)))
    return OpenWorkspaces(frozenset(targets), complete, code_app)


def check_window(scan: OpenWorkspaces, workspace_file: Path) -> WindowCheck:
    """Judge whether a window may be open for a session.

    Args:
        scan: Result of :func:`scan_open_workspaces`.
        workspace_file: The session's ``.code-workspace`` file.

    Returns:
        ``possibly_open`` when the file is held open, ``cant_tell`` when it
        isn't but the scan is incomplete, otherwise ``closed``.
    """
    if _comparable(workspace_file) in scan.targets:
        return "possibly_open"
    return "closed" if scan.complete else "cant_tell"


def read_code_status(code_app: Path | None) -> CodeStatus | None:
    """Ask VS Code for its windows through ``code --status``.

    The output holds the command lines of all processes under VS Code, so
    only the window titles are logged.

    Args:
        code_app: App bundle of the running VS Code.

    Returns:
        The window titles, or None when it can't be told: unknown app, ``code``
        not runnable, timeout or unknown output.
    """
    if code_app is None:
        return None
    command = [str(code_app / "Contents/Resources/app/bin/code"), "--status"]
    env_remove = [
        key for key in prepare_env(command, None, None) if key not in _STATUS_ENV_KEEP
    ]
    result = execute_subprocess(
        command,
        CommandOptions(timeout_seconds=_STATUS_TIMEOUT_SECONDS, env_remove=env_remove),
    )
    # The exit code is always 0 and says nothing.
    if result.timed_out or result.execution_error:
        return None
    titles = tuple(_WINDOW_LINE.findall(result.stdout))
    has_process_list = _PROCESS_LIST_HEADER.search(result.stdout) is not None
    if not titles and not has_process_list:
        return None
    logger.debug("code --status window titles: %s", titles)
    return CodeStatus(titles, has_process_list)
