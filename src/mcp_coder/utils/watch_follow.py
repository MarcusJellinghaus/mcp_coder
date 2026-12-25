"""Print the event lines a ``mcp-coder watch --output`` file gains, for the Monitor tool.

Polls FILE about once a second and prints each complete line that is an
event: a ``[HH:MM:SS] `` timestamped line or a ``  label: `` line. Log-scan
lines stay in the file. The file is opened once per poll and closed again at
once, so Windows can delete the run folder while this runs.

With ``important_only`` (``--important-only``) the lines ``NOISE`` matches
are hidden too: quiet and heartbeat ``still …`` lines, ``running`` build
lines, ``label:`` and ``waiting:`` lines. Hidden lines still move the cursor,
so they count as new lines for the idle limit.

Progress is kept in ``<FILE>.cursor``: the byte offset of the first unread
byte, saved once per poll that read new lines (temp file + ``os.replace``, a
Windows lock retried briefly). A restarted follower resumes there, so it
repeats at most the last burst and never skips a line. That holds because a
follower whose Monitor is gone exits (3) instead of reading on unseen. If
saving keeps failing, it warns once on stderr and goes on with the cursor in
memory; a restart then repeats everything since the last successful save.

Exit codes of ``follow``:
    0  printed the ``RESULT:`` line
    1  FILE disappeared after something was read, or writing stdout failed
    3  the process that started it is gone, or IDLE_LIMIT_SECONDS passed
       without a new line

Uses only the standard library and imports nothing from ``mcp_coder``, so it
can be loaded by file path.

Usage:
    mcp-coder watch --follow FILE [--important-only]
"""

import contextlib
import os
import re
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TypeVar

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

T = TypeVar("T")

EVENT = re.compile(r"^(?:\[\d\d:\d\d:\d\d\] |  label: )")
RESULT = re.compile(r"^\[\d\d:\d\d:\d\d\] RESULT: ")
NOISE = re.compile(
    r"^(?:\[\d\d:\d\d:\d\d\] (?:still |running |(?:\S+ )?(?:label|waiting): )|  label: )"
)
"""Lines ``--important-only`` hides: quiet and heartbeat lines, build starts, label and waiting lines."""
POLL_SECONDS = 1.0
# Above every Monitor timeout (the skills' ``timeout_ms`` 1800000, 10-min cap
# under -p), so only an orphan reaches it; change it with them.
IDLE_LIMIT_SECONDS = 35 * 60
# Images between the follower and the process to watch: the venv redirector,
# the base interpreter and the console-script launcher.
LAUNCHER_IMAGES = frozenset({"python.exe", "pythonw.exe", "mcp-coder.exe"})
_RETRY_ATTEMPTS = 5
_RETRY_DELAY = 0.05  # seconds; a lock released after 120 ms cleared on the 4th try


def watched_ancestor(
    start: int | None, table: Mapping[int, tuple[int, str]]
) -> int | None:
    """Return the first process from ``start`` upwards that is no launcher.

    ``table`` maps a pid to its parent pid and image name. Ancestors whose
    image is in ``LAUNCHER_IMAGES`` (case-insensitive) are skipped; the walk
    stops at a pid missing from the table and on a cycle (PID reuse).

    Returns:
        The pid to watch, or ``None`` when there is none (the caller then
        treats the parent as alive).
    """
    pid, seen = start, set()
    while (
        pid
        and pid in table
        and pid not in seen
        and table[pid][1].lower() in LAUNCHER_IMAGES
    ):
        seen.add(pid)
        pid = table[pid][0]
    return pid or None


if sys.platform == "win32":

    def make_parent_alive() -> Callable[[], bool]:
        """Return a check whether the first ancestor that is no launcher still runs.

        Ending the Monitor kills the shell but not the launchers between it and
        this process (venv redirector, ``mcp-coder.exe``), so the first
        ancestor that is none of them is the process to watch. An ancestor
        that can't be found or opened counts as alive; the idle limit ends
        the run.

        Returns:
            A function that is ``False`` once the watched ancestor has exited.
        """

        class PROCESSENTRY32W(ctypes.Structure):  # pylint: disable=invalid-name
            """The Toolhelp32 process entry."""

            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        snapshot_fn = kernel32.CreateToolhelp32Snapshot
        snapshot_fn.restype = wintypes.HANDLE
        snapshot_fn.argtypes = [wintypes.DWORD, wintypes.DWORD]
        first_fn = kernel32.Process32FirstW
        first_fn.restype = wintypes.BOOL
        first_fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        next_fn = kernel32.Process32NextW
        next_fn.restype = wintypes.BOOL
        next_fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        close_fn = kernel32.CloseHandle
        close_fn.restype = wintypes.BOOL
        close_fn.argtypes = [wintypes.HANDLE]
        open_fn = kernel32.OpenProcess
        open_fn.restype = wintypes.HANDLE
        open_fn.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        wait_fn = kernel32.WaitForSingleObject
        wait_fn.restype = wintypes.DWORD
        wait_fn.argtypes = [wintypes.HANDLE, wintypes.DWORD]

        snapshot = snapshot_fn(0x2, 0)  # TH32CS_SNAPPROCESS
        if snapshot is None or snapshot == ctypes.c_void_p(-1).value:
            return lambda: True
        table: dict[int, tuple[int, str]] = {}
        entry = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
        more = first_fn(snapshot, ctypes.byref(entry))
        while more:
            table[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
            more = next_fn(snapshot, ctypes.byref(entry))
        close_fn(snapshot)

        start: int | None = os.getppid()
        if sys.executable != getattr(sys, "_base_executable", sys.executable):
            # Skip the venv launcher.
            start = table[start][0] if start in table else None
        ancestor = watched_ancestor(start, table)
        # SYNCHRONIZE access; the handle stays open for the life of the process.
        handle = open_fn(0x00100000, False, ancestor) if ancestor else None
        if not handle:
            return lambda: True
        return lambda: bool(wait_fn(handle, 0) == 0x102)  # WAIT_TIMEOUT

else:

    def make_parent_alive() -> Callable[[], bool]:
        """Return a check whether the parent process still runs.

        Returns:
            A function that is ``False`` once this process was reparented.
        """
        parent = os.getppid()
        return lambda: os.getppid() == parent


def _retry(call: Callable[[], T]) -> T:
    """Run ``call``, retrying a ``PermissionError`` (a Windows file lock).

    Other exceptions pass through at once. Sleeps with ``time.sleep``, not
    ``follow``'s injected ``sleep``.

    Returns:
        What ``call`` returned.

    Raises:
        PermissionError: When the last attempt still fails with one.
        AssertionError: Never; ends the loop for the type checker.
    """
    for attempt in range(_RETRY_ATTEMPTS):
        try:
            return call()
        except PermissionError:
            if attempt == _RETRY_ATTEMPTS - 1:
                raise
            time.sleep(_RETRY_DELAY)
    raise AssertionError("unreachable")


def save_cursor(cursor_file: Path, cursor: int) -> None:
    """Replace the cursor file in one step, so a kill leaves the old or new value.

    A ``PermissionError`` on the replace is retried; the last one is raised.
    """
    tmp = cursor_file.with_name(cursor_file.name + ".tmp")
    tmp.write_text(str(cursor), encoding="ascii")
    _retry(lambda: os.replace(tmp, cursor_file))


def follow(
    file: Path,
    sleep: Callable[[float], None] = time.sleep,
    parent_alive: Callable[[], bool] | None = None,
    *,
    important_only: bool = False,
) -> int:
    """Follow ``file`` until its ``RESULT:`` line.

    ``important_only`` also hides the lines ``NOISE`` matches; the cursor
    still moves past them.

    Returns:
        The exit code: 0, 1 or 3 (see the module docstring).
    """
    if parent_alive is None:
        parent_alive = make_parent_alive()
    cursor_file = file.with_name(file.name + ".cursor")
    cursor = (
        int(_retry(lambda: cursor_file.read_text(encoding="ascii")))
        if cursor_file.exists()
        else 0
    )
    idle_limit = int(IDLE_LIMIT_SECONDS / POLL_SECONDS)
    idle = 0
    warned = False
    while True:
        # Checked before reading, so an orphan neither prints nor moves the cursor.
        if not parent_alive():
            return 3
        start = cursor
        try:
            with file.open("rb") as stream:
                stream.seek(cursor)
                data = stream.read()
        except FileNotFoundError:
            if cursor > 0:
                print(f"ERROR: {file} disappeared", file=sys.stderr)
                return 1
            data = b""
        code: int | None = None
        # Only complete lines: a half-written last line is read again next poll.
        for raw in data[: data.rfind(b"\n") + 1].split(b"\n")[:-1]:
            line = raw.decode("utf-8", "replace").rstrip("\r")
            if EVENT.match(line) and not (important_only and NOISE.match(line)):
                try:
                    print(line, flush=True)
                except OSError:
                    code = 1  # cursor stays before this line: printed again next time
                    break
            cursor += len(raw) + 1
            if RESULT.match(line):
                code = 0
                break
        # Saved before sleeping, so a follower killed while idle resumes here.
        if cursor > start:
            try:
                save_cursor(cursor_file, cursor)
            except OSError as exc:
                if not warned:
                    warned = True
                    with contextlib.suppress(OSError):
                        print(
                            f"WARNING: could not save {cursor_file}: {exc}",
                            file=sys.stderr,
                        )
        if code is not None:
            return code
        idle = 0 if cursor > start else idle + 1
        if idle >= idle_limit:
            return 3
        sleep(POLL_SECONDS)
