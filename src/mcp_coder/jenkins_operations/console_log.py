"""The label-from-log parser and the status merge of Jenkins watch.

Scans a build's console log, mainly its command section (between the
Executor's "command execution ===" and "archive after execution ===" lines),
for errors, warnings and deciding lines, finds the last label change, and
merges the label a log ended on with a GitHub read of the issue.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from .executor import BUILD_NAME, SECTION_END_MARKER, SECTION_START_MARKER

# Matches the line update_workflow_label logs on success and the line
# cli/commands/set_status.py logs. jenkins_watch parses saved logs with it:
# change both emitters and this pattern together.
LABEL_CHANGE = re.compile(
    r"Successfully updated issue #\d+ label: (?P<change>.+)$"
    r"|Updated issue #\d+ to (?P<status>\S+)"
)

# Optional Timestamper prefix, e.g. "[10:00:00] " or "[2026-11-29T10:00:00.123Z] ".
_TS = r"(?:\[[0-9][0-9:.TZ+-]*\] ?)?"
# Jenkins' Text Finder plugin quotes the patterns it searched for, " - ERROR - " included.
IGNORED = re.compile(rf"^{_TS}\[Text Finder\]")
# The Executor script echoes these around the mcp-coder command. Anchored, so the
# echoed script source ("echo command execution ...") does not match.
SECTION_START = re.compile(rf"^{_TS}{re.escape(SECTION_START_MARKER)}\s+=+\s*$")
SECTION_END = re.compile(rf"^{_TS}{re.escape(SECTION_END_MARKER)}\s+=+\s*$")
_TS_PREFIX = re.compile(rf"^{_TS}")

# A whole line (after one Timestamper prefix) starts a traceback block. The first
# non-indented line after it is the exception line when it has this shape, e.g.
# "ValueError: no plan file found" or "KeyboardInterrupt".
TRACEBACK_HEADER = "Traceback (most recent call last):"
_EXCEPTION_LINE = re.compile(r"^[A-Za-z_][\w.]*(?::.*)?$")

# An "ERROR:" / "CRITICAL:" line at OUTPUT level may carry its message on the
# following lines; up to this many plain lines after it are "error" matches.
MAX_CONTINUATION_LINES = 5
ERROR_START = re.compile(rf"^{_TS}(ERROR|CRITICAL):")
# Matched on the bare line: a cmd prompt echo ("C:\env>echo x") or a [Pipeline] line.
_STOP = re.compile(r"^[A-Za-z]:\\[^>]*>|^\[Pipeline\]")
_STEP_LINE = re.compile(r"\bstep \d+/\d+\b", re.IGNORECASE)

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
            rf"|^{_TS}WARNING: Reason: |{LABEL_CHANGE.pattern}"
            rf"|Skipped set-status|Workflow failed|^{_TS}Finished: "
        ),
    ),
    ("warning", re.compile(rf" - WARNING - |^{_TS}WARNING: ")),
)

MAX_PRINTED_MATCHES = 25
# Warnings can be long and are rarely the cause; errors and decisions print in full.
MAX_WARNING_WIDTH = 200


@dataclass(frozen=True)
class LogMatch:
    """One log line worth a look."""

    kind: str
    line_number: int
    text: str


@dataclass(frozen=True)
class LogExcerpt:
    """The matched lines of a log, as the watcher prints them."""

    matches: tuple[LogMatch, ...]  # at most MAX_PRINTED_MATCHES; warnings cut
    total: int  # all matches, before the cap


def watch_log_filename(number: int, display_name: str, saved_at: datetime) -> str:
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

    After a whole-line traceback header, the first non-indented line is an
    "error" match when it is exception-shaped, whatever LOG_PATTERNS says.
    After an "ERROR:" / "CRITICAL:" line, up to MAX_CONTINUATION_LINES plain
    lines are "error" matches too, until a line with its own kind or a stop line.

    Args:
        log: Console log text
        first: First line number to scan (1-based)
        last: Last line number to scan, None for the end of the log

    Returns:
        Matches in log order; each line counts once, under its first kind
    """
    matches = []
    in_traceback = False
    remaining = 0
    for line_number, text in enumerate(log.splitlines(), start=1):
        if line_number < first or (last is not None and line_number > last):
            continue
        if IGNORED.match(text):
            continue
        bare = strip_timestamp(text)
        kind: str | None = None
        if in_traceback and not bare[:1].isspace():
            in_traceback = False
            if _EXCEPTION_LINE.match(bare):
                kind = "error"
        if kind is None:
            kind = next((k for k, regex in LOG_PATTERNS if regex.search(text)), None)
        kind, remaining = _continuation(kind, remaining, text, bare)
        if kind is not None:
            matches.append(LogMatch(kind, line_number, text))
        if bare == TRACEBACK_HEADER:
            in_traceback = True
    return matches


def _continuation(
    kind: str | None, remaining: int, text: str, bare: str
) -> tuple[str | None, int]:
    """Apply the multi-line error rule to one line.

    Args:
        kind: The line's own kind, None without one
        remaining: Continuation lines still allowed before this line
        text: Console log line
        bare: The line without its Timestamper prefix

    Returns:
        The line's kind and the continuation lines allowed after it
    """
    if kind is not None:
        armed = kind == "error" and ERROR_START.match(text) is not None
        return kind, MAX_CONTINUATION_LINES if armed else 0
    if not remaining or _ends_continuation(text, bare):
        return None, 0
    return "error", remaining - 1


def _ends_continuation(text: str, bare: str) -> bool:
    """Return whether a line ends a multi-line error without being part of it.

    Args:
        text: Console log line
        bare: The line without its Timestamper prefix

    Returns:
        True for a blank line, a cmd prompt echo, a [Pipeline] line, a
        section marker or a step line
    """
    return bool(
        not bare.strip()
        or _STOP.match(bare)
        or SECTION_START.match(text)
        or SECTION_END.match(text)
        or _STEP_LINE.search(bare)
    )


def strip_timestamp(text: str) -> str:
    """Return the line without one leading Timestamper prefix.

    Args:
        text: Console log line

    Returns:
        The line after its "[10:00:00] "-style prefix; the line itself without one
    """
    return _TS_PREFIX.sub("", text, count=1)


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


def log_excerpt(
    matches: Sequence[LogMatch], clean: Callable[[str], str] | None = None
) -> LogExcerpt:
    """Return the matches as the watcher prints them.

    Args:
        matches: Result of scan_log
        clean: Applied to each kept line before a warning is cut, so a
            redaction sees the whole line (a secret split by the cut would
            no longer match its pattern)

    Returns:
        The first MAX_PRINTED_MATCHES matches, cleaned, warnings cut at
        MAX_WARNING_WIDTH characters, and the number of all matches
    """
    shown = []
    for match in matches[:MAX_PRINTED_MATCHES]:
        text = clean(match.text) if clean is not None else match.text
        if match.kind == "warning":
            text = text[:MAX_WARNING_WIDTH]
        shown.append(match if text == match.text else replace(match, text=text))
    return LogExcerpt(tuple(shown), len(matches))


@dataclass(frozen=True)
class LogBlock:
    """The scan block of a saved log, as the watchers print it."""

    # "  log: <path> (<n> lines; <where>; error <n>, decision <n>, warning <n>)"
    header: str
    change: str | None  # label_change of the scan, e.g. "a → b"; None without one
    # "  <line no. right-aligned in 6>: <text>" ..., then the "more" line when cut
    lines: tuple[str, ...]


def log_block(
    text: str, path: Path | str, clean: Callable[[str], str] | None = None
) -> LogBlock:
    """Scan a saved console log and format the block the watchers print for it.

    Scans the command section, or the whole log without one. Both watchers
    print this block, so its format cannot drift between them.

    Args:
        text: Console log text
        path: Where the log was saved, for the header
        clean: Passed to log_excerpt; applied to the match lines only, the
            header holds no log text

    Returns:
        The header line, the last label change and the numbered match lines
    """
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
    excerpt = log_excerpt(matches, clean)
    lines = [f"  {match.line_number:>6}: {match.text}" for match in excerpt.matches]
    if excerpt.total > len(excerpt.matches):
        lines.append(
            f"  ... {excerpt.total - len(excerpt.matches)} more, see the log file"
        )
    return LogBlock(
        f"  log: {path} ({len(text.splitlines())} lines; {where}; {counts})",
        label_change(matches),
        tuple(lines),
    )


def read_log(
    text: str, clean: Callable[[str], str] | None = None
) -> tuple[str | None, LogExcerpt]:
    """Scan a console log once for its last label and its matched lines.

    Scans the command section, or the whole log without one.

    Args:
        text: Console log text
        clean: Passed to log_excerpt; the label is read from the raw lines

    Returns:
        (label, excerpt): the label the last label change ends on, None when
        the log changed no label; the excerpt of the scan's matches
    """
    section = command_section(text)
    matches = scan_log(text, *section) if section else scan_log(text)
    change = label_change(matches)
    return (new_label(change) if change else None), log_excerpt(matches, clean)


def log_label(text: str) -> str | None:
    """Return the label a console log's last label change ends on.

    Args:
        text: Console log text

    Returns:
        The new label; None when the log changed no label
    """
    return read_log(text)[0]


@dataclass(frozen=True)
class IssueRead:
    """The issue as one GitHub read saw it."""

    names: list[str]  # all labels on the issue
    closed: bool
    updated_at: datetime | None  # timezone-aware UTC
    dependency_blocked: bool = False  # an open native "blocked by" issue
    # When the issue cache was last refreshed (timezone-aware UTC), None when unknown.
    read_at: datetime | None = None


def status_labels(names: list[str]) -> list[str]:
    """Return the workflow status labels among an issue's labels.

    Args:
        names: Label names on the issue

    Returns:
        The names starting with "status-", in the given order
    """
    return [name for name in names if name.startswith("status-")]


def current_status(
    log_label: str | None,
    log_end: datetime | None,
    read: IssueRead | None,
    read_at: datetime | None = None,
) -> list[str] | None:
    """Merge the log's last label and the GitHub read into the issue's status labels.

    The read wins when the issue was last updated after the build ended, or
    when the read itself was taken after the build ended: either way it already
    holds the build's label change. Otherwise the cache may not have that
    change yet, and the log's label wins.

    Args:
        log_label: Label the newest build's log ended on, None without one
        log_end: When that build ended, None when unknown
        read: Result of GitHubCheck.read, None without one
        read_at: When the issue was read, e.g. the issue cache's last
            check; None when unknown. Never the issue's ``updated_at``.

    Returns:
        The status labels; None when no label is known
    """
    if read is None:
        return [log_label] if log_label else None
    if log_label is None or log_end is None:
        return status_labels(read.names)
    newer = read.updated_at is not None and read.updated_at > log_end
    read_after = read_at is not None and read_at > log_end
    return status_labels(read.names) if newer or read_after else [log_label]
