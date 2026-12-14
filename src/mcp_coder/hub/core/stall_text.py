"""Text of a UI stall record: message format, parser, CPU line, condensed stacks.

Shared by the stall logger (``hub/ui/stall.py``, which writes the records) and
the diagnostics export (``hub/core/diagnostics.py``, which summarises them).
It lives in ``hub/core`` and imports no Qt, so the export can read the records
without ``hub/core`` importing ``hub/ui``. It must not import ``diagnostics``,
which imports it.

Every stack is printed innermost frame first: the record is capped by a plain
text cut, which therefore only ever drops outer frames and later threads; the
frame that was running when the stall was sampled always survives.
"""

from __future__ import annotations

import linecache
import re
import threading
from collections.abc import Mapping, Sequence
from pathlib import PurePath
from types import CodeType, FrameType

from .workers import DaemonWorkers

__all__ = [
    "MAX_CPU_TEXT",
    "MAX_STALL_TEXT",
    "STALL_LOGGER",
    "STALL_MESSAGE",
    "UI_AT_LOOP",
    "UI_NAME",
    "format_cpu",
    "format_frames",
    "format_stacks",
    "is_idle",
    "stall_ms",
]

STALL_LOGGER = "mcp_coder.hub.ui.stall"
"""Logger that receives one record per stall."""

STALL_MESSAGE = "UI stalled %.0f ms\n%s"
"""Format of a stall record: duration in ms, then the CPU line and the stacks."""

MAX_CPU_TEXT = 150
"""Cap of the CPU line; ``MAX_STALL_TEXT`` is lowered by as much."""

MAX_STALL_TEXT = 1650
"""Cap of the stacks text; with the record head, the CPU line (``MAX_CPU_TEXT``)
and the log prefix the record stays below the diagnostics ``MAX_TEXT``."""

UI_NAME = "UI"
"""Label of the UI thread's stack."""

UI_AT_LOOP = "UI at app.exec() (Qt/C++ or GIL wait)"
"""The UI block when no Python frame runs inside the event loop."""

_IDLE_CODES = frozenset(
    {
        threading.Condition.wait.__code__,
        # Blocked in the C ``SimpleQueue.get``: ``_loop`` is the top frame.
        DaemonWorkers._loop.__code__,  # pylint: disable=protected-access
    }
)

_STALL_MS = re.compile(r"UI stalled (\d+) ms")


def is_idle(frame: FrameType) -> bool:
    """Whether ``frame`` is a thread waiting for work.

    Covers ``Event.wait`` and ``Queue.get`` (both end in ``Condition.wait``) and
    an idle ``DaemonWorkers`` worker.

    Returns:
        True when the frame's code is one of the waiting functions.
    """
    return frame.f_code in _IDLE_CODES


def format_frames(frame: FrameType, stop_code: CodeType | None = None) -> list[str]:
    """One line per frame from ``frame`` outwards, innermost first.

    Args:
        frame: The innermost frame of the stack.
        stop_code: The walk stops before the first frame running this code;
            ``None`` or not on the stack → the full stack.

    Returns:
        ``<last two path parts>:<line> <function>: <source line>`` per frame;
        without ``: <source line>`` when the source is unavailable.
    """
    lines: list[str] = []
    current: FrameType | None = frame
    while current is not None and current.f_code is not stop_code:
        code = current.f_code
        lineno = current.f_lineno
        path = "/".join(PurePath(code.co_filename).parts[-2:])
        line = f"{path}:{lineno} {code.co_name}"
        source = linecache.getline(code.co_filename, lineno).strip()
        lines.append(f"{line}: {source}" if source else line)
        current = current.f_back
    return lines


def format_stacks(
    threads: Sequence[tuple[str, FrameType]], loop_code: CodeType | None = None
) -> str:
    """Condensed stacks of the sampled threads, capped at ``MAX_STALL_TEXT``.

    Args:
        threads: ``(name, innermost frame)`` per thread; ``UI_NAME`` marks the
            UI thread.
        loop_code: Code of the frame that runs the event loop; the UI stack is
            cut there, so only the frames inside the loop remain.

    Returns:
        One block per thread: an idle non-UI thread as ``--- <name> --- idle``,
        the UI thread with nothing inside the loop as ``UI_AT_LOOP``, any other
        as ``--- <name> --- (innermost first)`` and its frame lines. A longer
        text is cut and ends with ``…``.
    """
    blocks: list[str] = []
    for name, frame in threads:
        is_ui = name == UI_NAME
        if not is_ui and is_idle(frame):
            blocks.append(f"--- {name} --- idle")
            continue
        lines = format_frames(frame, loop_code if is_ui else None)
        if is_ui and not lines:
            blocks.append(UI_AT_LOOP)
        else:
            blocks.append(f"--- {name} --- (innermost first)\n" + "\n".join(lines))
    text = "\n".join(blocks)
    return text if len(text) <= MAX_STALL_TEXT else text[:MAX_STALL_TEXT] + "…"


def format_cpu(
    names: Mapping[int, str],
    before: Mapping[int, float],
    after: Mapping[int, float],
) -> str:
    """CPU seconds each watched thread used between two samples.

    Args:
        names: Label per native thread id.
        before: CPU seconds per native thread id at stall detection.
        after: CPU seconds per native thread id at the end of the stall.

    Returns:
        ``CPU over stall: UI 1.20 s, hub-publish-0 0.85 s``, largest first,
        only threads in both samples; ``""`` when there are none. A longer
        line is cut at ``MAX_CPU_TEXT`` and ends with ``…``.
    """
    deltas = [
        (after[ident] - before[ident], name)
        for ident, name in names.items()
        if ident in before and ident in after
    ]
    if not deltas:
        return ""
    deltas.sort(reverse=True)
    text = "CPU over stall: " + ", ".join(
        f"{name} {delta:.2f} s" for delta, name in deltas
    )
    return text if len(text) <= MAX_CPU_TEXT else text[:MAX_CPU_TEXT] + "…"


def stall_ms(message: str) -> int | None:
    """Duration of a stall record.

    Returns:
        The milliseconds of a ``UI stalled N ms`` message, else ``None``.
    """
    match = _STALL_MS.match(message)
    return int(match.group(1)) if match else None
