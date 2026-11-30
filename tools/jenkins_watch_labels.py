"""Log scanning, the label rule from labels.json and the GitHub issue read for
tools/jenkins_watch.py.
"""

import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from mcp_coder.utils.jenkins_operations import JenkinsClient, JenkinsError

MAX_PRINTED_MATCHES = 25
# Warnings can be long and are rarely the cause; errors and decisions print in full.
MAX_WARNING_WIDTH = 200
# Optional Timestamper prefix, e.g. "[10:00:00] " or "[2026-11-29T10:00:00.123Z] ".
_TS = r"(?:\[[0-9][0-9:.TZ+-]*\] ?)?"
# Jenkins' Text Finder plugin quotes the patterns it searched for, " - ERROR - " included.
IGNORED = re.compile(rf"^{_TS}\[Text Finder\]")
# The Executor script echoes these around the mcp-coder command. Anchored, so the
# echoed script source ("echo command execution ...") does not match.
SECTION_START = re.compile(rf"^{_TS}command execution\s+=+\s*$")
SECTION_END = re.compile(rf"^{_TS}archive after execution\s+=+\s*$")
# Executor display name: "<repo> - #<issue> - <step> - #<build>".
BUILD_NAME = re.compile(r" - #(?P<issue>\d+) - (?P<step>.+) - #\d+$")

# Label changes: mcp-coder's label_transitions, and its set-status command.
LABEL_CHANGE = re.compile(
    r"Successfully updated issue #\d+ label: (?P<change>.+)$|Updated issue #\d+ to (?P<status>\S+)"
)

# Checked in this order, first match wins: decisions before warnings, because the
# review handoff logs its banner and its reason at WARNING level. Each level has
# two formats: " - WARNING - " at --log-level INFO, "WARNING: " at the line start
# at OUTPUT.
LOG_PATTERNS = (
    (
        "error",
        re.compile(
            rf" - (ERROR|CRITICAL) - |^{_TS}(ERROR|CRITICAL):"
            r"|Traceback \(most recent call last\)"
        ),
    ),
    (
        "decision",
        re.compile(
            r"Blocked marker found:|REVIEW HANDED OFF| - Reason: "
            rf"|^{_TS}WARNING: Reason: |Successfully updated issue #\d+ label:"
            rf"|Updated issue #\d+ to |Skipped set-status|Workflow failed|^{_TS}Finished: "
        ),
    ),
    ("warning", re.compile(rf" - WARNING - |^{_TS}WARNING: ")),
)


@dataclass(frozen=True)
class LogMatch:
    """One log line worth a look."""

    kind: str
    line_number: int
    text: str


def log_filename(number: int, display_name: str, saved_at: datetime) -> str:
    """Return the file name for a saved console log.

    The save time keeps a running build's earlier snapshots.

    Args:
        number: Build number
        display_name: Jenkins displayName; issue and step are taken from it
        saved_at: When the log is saved

    Returns:
        E.g. "jenkins_log_43_implement_3174_2026-11-26_19-04-08.txt", or
        "jenkins_log_3174_<time>.txt" for a build without an Executor name
    """
    match = BUILD_NAME.search(display_name)
    issue_step = ""
    if match:
        step = re.sub(r"[^\w-]", "_", match["step"])
        issue_step = f"{match['issue']}_{step}_"
    return f"jenkins_log_{issue_step}{number}_{saved_at:%Y-%m-%d_%H-%M-%S}.txt"


def command_section(log: str) -> tuple[int, int] | None:
    """Return the lines of the mcp-coder command's output in an Executor log.

    Args:
        log: Console log text

    Returns:
        First and last line number (1-based, the markers included); the last is
        the end of the log while the build runs or after a crash. None when the
        command never started.
    """
    lines = log.splitlines()
    start = next((i for i, text in enumerate(lines) if SECTION_START.match(text)), None)
    if start is None:
        return None
    end = next(
        (i for i in range(start + 1, len(lines)) if SECTION_END.match(lines[i])),
        len(lines) - 1,
    )
    return start + 1, end + 1


def scan_log(log: str, first: int = 1, last: int | None = None) -> list[LogMatch]:
    """Find the errors, warnings and deciding lines in a console log.

    Args:
        log: Console log text
        first: First line number to scan (1-based)
        last: Last line number to scan, None for the end of the log

    Returns:
        Matches in log order; each line counts once, under its first kind
    """
    matches = []
    for line_number, text in enumerate(log.splitlines(), start=1):
        if line_number < first or (last is not None and line_number > last):
            continue
        if IGNORED.match(text):
            continue
        kind = next((k for k, regex in LOG_PATTERNS if regex.search(text)), None)
        if kind is not None:
            matches.append(LogMatch(kind, line_number, text))
    return matches


def label_change(matches: list[LogMatch]) -> str | None:
    """Return the last label change among the scan's matches.

    Args:
        matches: Result of scan_log

    Returns:
        E.g. "status-06:implementing → status-07:code-review", or the new label
        alone for set-status; None when the label did not change
    """
    for match in reversed(matches):
        found = LABEL_CHANGE.search(match.text)
        if found:
            return found["change"] or found["status"]
    return None


def new_label(change: str) -> str:
    """Return the label a change ends on: the part after " → ", or the bare label.

    Args:
        change: Result of label_change

    Returns:
        The new label
    """
    return change.split(" → ")[-1]


def inspect_log(
    client: JenkinsClient,
    job_path: str,
    number: int,
    log_dir: Path,
    display_name: str = "",
    saved_at: datetime | None = None,
) -> tuple[bool, str | None]:
    """Save a build's console log (so far, if it still runs) and print what the scan found.

    Args:
        client: Jenkins client
        job_path: Full job path, e.g. "Windows-Agents/Executor"
        number: Build number
        log_dir: Directory for the log file
        display_name: Jenkins displayName, for the file name
        saved_at: Save time for the file name; None for now

    Returns:
        (saved, label): saved is False if the log could not be downloaded or
        saved; label is the label the last label change ends on, None without one
    """
    target = log_dir / log_filename(number, display_name, saved_at or datetime.now())
    try:
        text = client.get_console_output(job_path, number)
        log_dir.mkdir(parents=True, exist_ok=True)
        # newline="": the log already has CRLF; text mode would write CR CR LF on Windows.
        target.write_text(text, encoding="utf-8", newline="")
    except (JenkinsError, OSError) as e:
        print(f"  log download failed: {e}", flush=True)
        return False, None
    section = command_section(text)
    if section is None:
        where = "no command section, whole log scanned"
        matches = scan_log(text)
    else:
        where = f"command section: lines {section[0]}-{section[1]}"
        matches = scan_log(text, *section)
    counts = ", ".join(
        f"{kind} {sum(m.kind == kind for m in matches)}" for kind, _ in LOG_PATTERNS
    )
    print(f"  log: {target} ({len(text.splitlines())} lines; {where}; {counts})")
    change = label_change(matches)
    if change:
        print(f"  label: {change}")
    for match in matches[:MAX_PRINTED_MATCHES]:
        shown = (
            match.text[:MAX_WARNING_WIDTH] if match.kind == "warning" else match.text
        )
        print(f"  {match.line_number:>6}: {shown}")
    if len(matches) > MAX_PRINTED_MATCHES:
        print(f"  ... {len(matches) - MAX_PRINTED_MATCHES} more, see the log file")
    sys.stdout.flush()
    return True, new_label(change) if change else None
