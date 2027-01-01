"""Detection snapshot + signal gathering for vscodeclaude session state.

This module is the ``detect`` stage of the detect -> assess -> decide ->
render/apply pipeline. It and :mod:`.macos_windows` are the only places that
touch psutil/win32. It produces :class:`DetectionSignals`; everything
downstream is pure.

The whole point of :class:`DetectionSnapshot` is R4 (no age-skew): all three
module caches (processes, window titles, PIDs) are populated, the folders of
running setup processes and, on macOS, the open workspaces scanned, in
immediate succession so no signal ages relative to another. ``gather_signals``
then reads only the frozen snapshot + the session dict + ``Path`` existence +
the stored PID, computing the raw signals plus ``directory_empty`` / ``within_grace`` /
``window_count`` / ``title_authoritative`` as plain values.
"""

import logging
import os
import platform
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psutil

from .macos_windows import (
    Answer,
    OpenWorkspaces,
    check_window,
    forget,
    recall,
    scan_open_workspaces,
)
from .types import DetectionSignals, VSCodeClaudeSession, WindowCheck
from .workspace import get_workspace_file_path

# Optional Windows-only imports for window title detection
try:
    import win32gui
    import win32process

    HAS_WIN32GUI = True
except ImportError:
    HAS_WIN32GUI = False

logger = logging.getLogger(__name__)

# Exact process names for VSCode on each platform.
# Using exact match prevents false positives from processes whose names
# contain "code" as a substring (e.g. "my-code-tool.exe").
VSCODE_PROCESS_NAMES = {"code.exe", "code"}  # Windows / Linux+macOS


# Seconds after launch during which a negative window-title check is not
# trusted (covers VSCode cold-start and extension reinstall delays). Beyond
# this window the title check is authoritative on Windows when win32gui is
# available, window enumeration succeeded, the session has a repo, and at
# least one VSCode window was seen while Code.exe runs.
LAUNCH_GRACE_SECONDS = 60.0

# Module the session's startup script runs; its argument is the session folder.
SETUP_MODULE = "mcp_coder.workflows.vscodeclaude.session_setup"


def check_vscode_running(
    pid: int | None,
    expected_create_time: float | None,
) -> bool:
    """Check if VSCode process is still running and is the expected process.

    Args:
        pid: Process ID to check (None returns False)
        expected_create_time: Stored ``create_time`` for the process. When
            provided, must match the live process's ``create_time`` within
            one second; otherwise the PID has been reused by a different
            process and this returns False. Pass ``None`` to skip the
            identity check (loose name-only behaviour).

    Returns:
        True if process exists, is a running VSCode process, and (when
        expected_create_time is provided) has a matching create_time.
    """
    if pid is None:
        logger.debug("check_vscode_running: pid=None -> False")
        return False

    if not psutil.pid_exists(pid):
        logger.debug("check_vscode_running: pid=%d does not exist -> False", pid)
        return False
    try:
        process = psutil.Process(pid)
        if process.name().lower() not in VSCODE_PROCESS_NAMES:
            logger.debug(
                "check_vscode_running: pid=%d name=%s -> False",
                pid,
                process.name(),
            )
            return False
        if expected_create_time is not None:
            actual_create_time = process.create_time()
            if abs(actual_create_time - expected_create_time) > 1.0:
                logger.debug(
                    "check_vscode_running: pid=%d create_time mismatch "
                    "(expected=%.3f actual=%.3f) -> False",
                    pid,
                    expected_create_time,
                    actual_create_time,
                )
                return False
        logger.debug(
            "check_vscode_running: pid=%d name=%s -> True",
            pid,
            process.name(),
        )
        return True
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        logger.debug("check_vscode_running: pid=%d access error -> False", pid)
        return False


# Cache for VSCode processes to avoid repeated slow process iteration
_vscode_process_cache: dict[str, list[dict[str, Any]]] | None = None


def _get_vscode_processes(refresh: bool = False) -> list[dict[str, Any]]:
    """Get list of VSCode processes with their command lines.

    Process names come from a name-only scan; ``cmdline()`` is read only for
    processes whose name is in ``VSCODE_PROCESS_NAMES``, because reading the
    cmdline of every process is slow on Windows (access-denied processes cost
    tens of milliseconds each). A VSCode process whose cmdline cannot be read
    (``AccessDenied``, ``NoSuchProcess``, ``ZombieProcess``) is left out.

    Caches results to avoid repeated process iteration.
    Call with refresh=True at the start of operations to refresh the cache.

    Returns:
        List of dicts with 'pid' and 'cmdline_lower' keys
    """
    global _vscode_process_cache  # noqa: PLW0603  # module-level state, reset by tests

    if _vscode_process_cache is not None and not refresh:
        return _vscode_process_cache.get("processes", [])

    logger.debug("Scanning VSCode processes...")
    processes: list[dict[str, Any]] = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            proc_name = proc.info.get("name", "") or ""
            if proc_name.lower() not in VSCODE_PROCESS_NAMES:
                continue

            cmdline = proc.cmdline()
            # Store lowercase cmdline for fast matching
            cmdline_lower = " ".join(str(arg).lower() for arg in cmdline)
            processes.append(
                {
                    "pid": proc.info.get("pid"),
                    "cmdline_lower": cmdline_lower,
                }
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    _vscode_process_cache = {"processes": processes}
    logger.debug("Cached %d VSCode processes", len(processes))
    # Log first cmdline for debugging (truncated)
    if processes:
        sample = processes[0].get("cmdline_lower", "")[:200]
        logger.debug("Sample VSCode cmdline: %s...", sample)
    return processes


def clear_vscode_process_cache() -> None:
    """Clear the VSCode process cache.

    Call this at the start of operations to ensure fresh data.
    """
    global _vscode_process_cache  # noqa: PLW0603  # module-level state, reset by tests
    _vscode_process_cache = None


# Cache for VSCode window titles (Windows only).
# Each entry is (pid, title) where pid is the PID of the process that owns
# the window.
_vscode_window_cache: list[tuple[int, str]] | None = None


# Cache for VSCode process PIDs to avoid repeated lookups
_vscode_pids_cache: set[int] | None = None


def _get_vscode_pids() -> set[int]:
    """Get set of VSCode process IDs.

    Returns:
        Set of PIDs for Code.exe processes
    """
    global _vscode_pids_cache  # noqa: PLW0603  # module-level state, reset by tests
    if _vscode_pids_cache is not None:
        return _vscode_pids_cache

    pids: set[int] = set()
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            proc_name = proc.info.get("name", "") or ""
            if proc_name.lower() == "code.exe":
                pids.add(proc.info.get("pid"))
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    _vscode_pids_cache = pids
    return pids


def _get_vscode_window_titles(
    refresh: bool = False,
) -> tuple[list[tuple[int, str]], bool]:
    """Return (pid, title) pairs for visible VSCode windows plus a success flag.

    Uses win32gui to enumerate windows owned by Code.exe processes.
    This catches all VSCode windows including integrated terminals
    that don't have "Visual Studio Code" in the title. The PID is the
    process that owns the window.

    Args:
        refresh: Force refresh of cached titles

    Returns:
        ``(titles, ok)``: the (pid, title) tuples for visible VSCode-owned
        windows, and whether enumeration succeeded. ``([], False)`` without
        win32gui or when ``EnumWindows`` fails (failures are not cached).
    """
    global _vscode_window_cache, _vscode_pids_cache  # noqa: PLW0603  # module-level state, reset by tests

    if not HAS_WIN32GUI:
        return [], False

    if _vscode_window_cache is not None and not refresh:
        return _vscode_window_cache, True

    # Refresh PID cache when refreshing window cache
    if refresh:
        _vscode_pids_cache = None

    vscode_pids = _get_vscode_pids()
    logger.debug("Found %d VSCode processes: %s", len(vscode_pids), vscode_pids)

    entries: list[tuple[int, str]] = []

    def enum_callback(hwnd: int, _: Any) -> bool:
        """Callback for EnumWindows.

        Returns:
            Always True to continue enumeration.
        """
        try:
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if title:
                    # Check if window belongs to a VSCode process
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    if pid in vscode_pids:
                        entries.append((pid, title))
        except (  # noqa: S110 -- one bad window must not abort the enumeration
            Exception
        ):  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            pass  # Ignore errors for individual windows
        return True

    try:
        win32gui.EnumWindows(enum_callback, None)
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.warning("Failed to enumerate windows: %s", e)
        return [], False

    _vscode_window_cache = entries
    logger.debug("Found %d VSCode windows: %s", len(entries), entries)
    return entries, True


def clear_vscode_window_cache() -> None:
    """Clear the VSCode window title cache."""
    global _vscode_window_cache, _vscode_pids_cache  # noqa: PLW0603  # module-level state, reset by tests
    _vscode_window_cache = None
    _vscode_pids_cache = None


def get_pid_create_time(pid: int) -> float | None:
    """Return a process's ``create_time`` for identity matching, or None.

    Captures ``psutil.Process(pid).create_time()``; returns None when the process
    is gone or inaccessible (the loose name-only fallback used by callers that
    skip the create_time identity check).

    Args:
        pid: Process ID to query.

    Returns:
        The process ``create_time`` in Unix epoch seconds, or None on failure.
    """
    try:
        create_time: float = psutil.Process(pid).create_time()
        return create_time
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None


def _scan_setup_folders() -> frozenset[str]:
    """Resolved folders that a running setup process was started for.

    Processes are not filtered by name, because the interpreter's name varies.
    The argument list stays unjoined so a folder with spaces stays one path.
    Windows relies on window titles and returns nothing, also without pywin32.

    Returns:
        The ``realpath`` of each argument following :data:`SETUP_MODULE`.
    """
    if platform.system() == "Windows":
        return frozenset()
    folders: set[str] = set()
    for proc in psutil.process_iter():
        try:
            argv = proc.cmdline()
        except (
            psutil.NoSuchProcess,
            psutil.AccessDenied,
            psutil.ZombieProcess,
            OSError,
        ):
            continue
        if SETUP_MODULE in argv:
            index = argv.index(SETUP_MODULE) + 1
            if index < len(argv):
                folders.add(os.path.realpath(argv[index]))
    return frozenset(folders)


@dataclass(frozen=True)
class DetectionSnapshot:
    """Immutable snapshot of all VSCode detection state at one instant.

    Capturing processes, window titles, and PIDs together (R4) means no raw
    signal can age relative to another across a single run.
    """

    processes: tuple[dict[str, Any], ...]  # each: pid + cmdline_lower
    window_titles: tuple[tuple[int, str], ...]  # (owning_pid, title)
    pids: frozenset[int]
    window_enum_ok: bool
    captured_at: datetime
    setup_folders: frozenset[str] = frozenset()  # resolved paths
    open_workspaces: OpenWorkspaces | None = None  # scanned on macOS only


def capture_detection_snapshot() -> DetectionSnapshot:
    """Populate ALL THREE caches at one instant and freeze the result.

    Refreshes the process cache, then the window-title cache (which also
    refreshes the PID cache), then reads the PID cache, scans for setup
    processes and, on macOS, for open workspaces. Capturing them in immediate
    succession is what guarantees R4 (no age-skew between signals).

    Returns:
        A frozen :class:`DetectionSnapshot` over the just-refreshed caches.
    """
    processes = _get_vscode_processes(refresh=True)
    window_titles, window_enum_ok = _get_vscode_window_titles(refresh=True)
    pids = _get_vscode_pids()
    return DetectionSnapshot(
        processes=tuple(processes),
        window_titles=tuple(window_titles),
        pids=frozenset(pids),
        window_enum_ok=window_enum_ok,
        captured_at=datetime.now(UTC),
        setup_folders=_scan_setup_folders(),
        open_workspaces=(
            scan_open_workspaces() if platform.system() == "Darwin" else None
        ),
    )


_NAME_CHAR = "a-z0-9_-"


def _contains_bounded(haystack: str, needle: str) -> bool:
    """Whether ``needle`` occurs in ``haystack`` not preceded/followed by a name char.

    Both arguments must already be lowercased. Any occurrence counts.

    Returns:
        ``True`` when some occurrence of ``needle`` is bounded on both sides.
    """
    pattern = rf"(?<![{_NAME_CHAR}]){re.escape(needle)}(?![{_NAME_CHAR}])"
    return re.search(pattern, haystack) is not None


def _title_binds(
    snapshot: DetectionSnapshot,
    issue_number: int | None,
    repo: str | None,
) -> bool:
    """Whether a VSCode window title binds to this session's issue + repo.

    Reads window titles from the frozen snapshot and matches the ``[#N``
    bracket + repo name. A workspace window has the format
    ``[#N stage] title - repo_name``; the repo name ends the string (there is
    no ``- Visual Studio Code`` suffix). Requiring the ``[#N`` bracket avoids
    false positives from tools that show bare issue numbers (e.g.
    ``#458 - mcp_coder``). Two boundary rules keep another session's window
    from binding: ``[#N`` must not be followed by a digit (``[#1342`` does not
    bind #134), and the repo name must not be preceded or followed by a name
    character (``mcp_coder_utils`` does not bind ``mcp_coder``).
    Title-positive is authoritative; it is intentionally independent of
    cmdline/PID so a restored window (no folder in cmdline) still reports
    ``title_match=True``.

    Returns:
        ``True`` when a snapshot window title binds to this issue + repo,
        ``False`` otherwise.
    """
    if not HAS_WIN32GUI:
        return False
    if issue_number is None or not repo:
        return False

    return any(
        title_matches(title, issue_number, repo)
        for _pid, title in snapshot.window_titles
    )


def title_matches(title: str, issue_number: int, repo: str) -> bool:
    """Whether one window title shows ``[#N`` and the bounded repo name.

    ``[#N`` must not be followed by a digit and the repo name (the part after
    the last ``/``) must not be continued by a name character.

    Returns:
        ``True`` when the title binds to this issue + repo.
    """
    repo_name = repo.split("/")[-1].lower()
    issue_re = re.compile(re.escape(f"[#{issue_number}") + r"(?!\d)")
    return bool(issue_re.search(title)) and _contains_bounded(title.lower(), repo_name)


_SW_RESTORE = 9
"""``ShowWindow`` command that restores a minimised window."""


def find_session_window(issue_number: int, repo: str) -> int | None:
    """Return the handle of a visible VS Code window of this issue + repo.

    Runs its own ``EnumWindows`` pass: no lock, no module cache is read or
    written, so it is safe beside a running detection.

    Returns:
        The first matching window handle owned by a VS Code process, or
        ``None`` without win32gui, on an enumeration failure or no match.
    """
    if not HAS_WIN32GUI:
        return None
    hwnds: list[int] = []

    def enum_callback(hwnd: int, _: Any) -> bool:
        """Collect visible windows whose title binds to the session.

        Returns:
            Always True to continue enumeration.
        """
        try:
            if win32gui.IsWindowVisible(hwnd) and title_matches(
                win32gui.GetWindowText(hwnd), issue_number, repo
            ):
                hwnds.append(hwnd)
        except (  # noqa: S110 -- one bad window must not abort the enumeration
            Exception
        ):  # pylint: disable=broad-exception-caught  # win32 raises pywintypes.error
            pass
        return True

    try:
        win32gui.EnumWindows(enum_callback, None)
    except Exception as e:  # pylint: disable=broad-exception-caught  # win32 raises pywintypes.error
        logger.debug("find_session_window: EnumWindows failed: %s", e)
        return None

    for hwnd in hwnds:
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if psutil.Process(pid).name().lower() in VSCODE_PROCESS_NAMES:
                return hwnd
        except Exception as e:  # pylint: disable=broad-exception-caught  # psutil.Error or pywintypes.error
            logger.debug("find_session_window: owner of %s unreadable: %s", hwnd, e)
            continue
    return None


def bring_window_to_front(hwnd: int) -> bool:
    """Restore the window if minimised and make it the foreground window.

    Returns:
        ``True`` once ``SetForegroundWindow`` returned; ``False`` on any error.
    """
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, _SW_RESTORE)
        win32gui.SetForegroundWindow(hwnd)
    except Exception as e:  # pylint: disable=broad-exception-caught  # win32 raises pywintypes.error
        logger.debug("bring_window_to_front(%s) failed: %s", hwnd, e)
        return False
    return True


def _cmdline_scan(
    snapshot: DetectionSnapshot, folder_path: str
) -> tuple[bool, int | None]:
    """Scan snapshot processes for one referencing the folder by path or name.

    Returns:
        ``(matched, pid)`` where ``pid`` is the first matching VSCode PID, or
        ``(False, None)`` when no process references the folder.
    """
    folder_str = str(folder_path).lower()
    folder_name = Path(folder_path).name.lower()
    for proc in snapshot.processes:
        cmdline_lower = proc.get("cmdline_lower", "")
        if _contains_bounded(cmdline_lower, folder_str) or _contains_bounded(
            cmdline_lower, folder_name
        ):
            return True, proc.get("pid")
    return False, None


def _age_since(timestamp: str | None, now: datetime) -> float:
    """Seconds from an ISO 8601 ``timestamp`` to ``now``, or ``inf`` if unusable.

    Returns:
        Elapsed seconds, or ``float("inf")`` when ``timestamp`` is missing,
        unparseable, or cannot be subtracted (naive vs. aware).
    """
    if timestamp is None:
        return float("inf")
    try:
        return (now - datetime.fromisoformat(timestamp)).total_seconds()
    except (ValueError, TypeError):
        return float("inf")


def _session_age_seconds(session: VSCodeClaudeSession, now: datetime) -> float:
    """Age of the session since its later of ``started_at`` / ``restarted_at``.

    Taking the smaller age (rather than comparing datetimes) tolerates mixed
    naive/aware timestamps. An absent or unparseable timestamp is ignored.

    Returns:
        Seconds since the most recent launch, or ``float("inf")`` when neither
        timestamp is usable.
    """
    return min(
        _age_since(session.get("started_at"), now),
        _age_since(session.get("restarted_at"), now),
    )


def launch_grace_end(session: VSCodeClaudeSession, now: datetime) -> datetime | None:
    """When the session's launch grace ends, measured as ``within_grace`` is.

    Returns:
        ``now`` plus the grace left since the later of ``started_at`` /
        ``restarted_at``; ``None`` once the grace is over or without a usable
        timestamp.
    """
    age = _session_age_seconds(session, now)
    if age >= LAUNCH_GRACE_SECONDS:
        return None
    return now + timedelta(seconds=LAUNCH_GRACE_SECONDS - age)


def windows_uncheckable(window_check: WindowCheck | None = None) -> bool:
    """Whether open VSCode windows cannot be ruled out without win32gui.

    A failed window enumeration does not count: it is a one-off, not a platform
    without window detection. A "possibly open" macOS window does not count
    either: VS Code is asked before anything is done to it.

    Args:
        window_check: The session's macOS check, None elsewhere.

    Returns:
        ``True`` without win32gui, unless the check says ``closed`` or
        ``possibly_open``.
    """
    return not HAS_WIN32GUI and window_check in (None, "cant_tell")


def queued_folder_deletable(workspace_file: Path) -> bool:
    """Whether a folder queued in ``.to_be_deleted`` may be deleted now.

    A queued folder may be open again, so the retry needs a window check.

    Args:
        workspace_file: The session's ``.code-workspace`` file.

    Returns:
        ``True`` with win32gui; on macOS only when the silent check says
        ``closed``; ``False`` where windows can't be checked.
    """
    if HAS_WIN32GUI:
        return True
    if platform.system() != "Darwin":
        return False
    return check_window(scan_open_workspaces(), workspace_file) == "closed"


def gather_signals(
    session: VSCodeClaudeSession, snapshot: DetectionSnapshot
) -> DetectionSignals:
    """Compute the raw signals for one session from the frozen snapshot.

    ``window_check`` is set when the snapshot holds a macOS scan. A silent
    ``closed`` drops the folder's window memory; otherwise a remembered
    "listed" answer counts as a title match and a remembered "can't tell"
    replaces the silent result.

    This is the IO/Windows boundary: it reads only the snapshot, the session
    dict, ``Path`` existence, and the stored PID. ``folder_exists`` and
    ``pid_alive`` are gathered INDEPENDENTLY (R6) — there is no folder-gone
    short-circuit, so a live process for a deleted folder stays reachable as a
    zombie precursor. ``directory_empty``, ``within_grace``, ``window_count``,
    ``title_authoritative`` and ``inactive_seconds`` are computed here as plain
    values so the downstream ``types``/``decide`` stay pure. An authoritative
    title miss logs the snapshot's window titles at DEBUG.

    Returns:
        A frozen :class:`DetectionSignals` with the raw signals plus
        ``directory_empty``, ``within_grace``, ``window_count``,
        ``title_authoritative`` and ``inactive_seconds``.
    """
    folder = session["folder"]
    folder_path = Path(folder)
    folder_exists = folder_path.exists()
    directory_empty = folder_exists and not any(folder_path.iterdir())

    title_match = _title_binds(snapshot, session["issue_number"], session.get("repo"))
    cmdline_match, found_pid = _cmdline_scan(snapshot, folder)
    pid_alive = check_vscode_running(
        session.get("vscode_pid"), session["vscode_pid_create_time"]
    )

    age_seconds = _session_age_seconds(session, snapshot.captured_at)
    within_grace = age_seconds < LAUNCH_GRACE_SECONDS
    # Capped by the session age: a stamp older than the last (re)start counts
    # only from that start. The minimum of ages tolerates naive/aware mixes.
    since = _age_since(session.get("inactive_since"), snapshot.captured_at)
    inactive_seconds = None if since == float("inf") else min(since, age_seconds)

    window_check = (
        None
        if snapshot.open_workspaces is None
        else check_window(
            snapshot.open_workspaces,
            get_workspace_file_path(str(folder_path.parent), folder_path.name),
        )
    )
    window_remembered = False
    if window_check == "closed":
        forget(folder)
    elif window_check is not None:
        remembered = recall(folder)
        if remembered is not None and remembered[0] == Answer.LISTED:
            title_match = window_remembered = True
        elif remembered is not None and remembered[0] == Answer.CANT_TELL:
            window_check = "cant_tell"

    window_count = len(snapshot.window_titles)
    title_authoritative = bool(
        HAS_WIN32GUI
        and snapshot.window_enum_ok
        and session.get("repo")
        and not (snapshot.pids and window_count == 0)
    )
    if title_authoritative and not title_match:
        logger.debug(
            "Title miss for #%s; VSCode windows: %s",
            session["issue_number"],
            list(snapshot.window_titles),
        )

    return DetectionSignals(
        folder_exists=folder_exists,
        title_match=title_match,
        cmdline_match=cmdline_match,
        pid_alive=pid_alive,
        found_pid=found_pid,
        age_seconds=age_seconds,
        within_grace=within_grace,
        directory_empty=directory_empty,
        window_count=window_count,
        title_authoritative=title_authoritative,
        inactive_seconds=inactive_seconds,
        setup_match=os.path.realpath(folder) in snapshot.setup_folders,
        windows_uncheckable=windows_uncheckable(window_check),
        window_check=window_check,
        window_remembered=window_remembered,
    )
