"""Summarise what ``hub.log`` says about GitHub: starts, exhausted budgets, failures.

Per budget window the hub found exhausted, prints how many minutes the budget
lasted. The hub names the reset time, a window lasts one hour, so the window's
start is known. The budget is shared by all processes and machines of the
account: a short window shows heavy spending, not that the hub did it.

Usage::

    python tools/github_traffic/hub_log_report.py
    python tools/github_traffic/hub_log_report.py --days 7
"""

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from _log_input import (  # type: ignore[import-not-found]  # noqa: E402
    Skipped,
    read_text,
)

DEFAULT_LOG = Path.home() / ".mcp_coder" / "logs" / "hub.log"
CORE_BUDGET = 5000

_LINE = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ ([A-Z]+) ([\w.]+): (.*)$"
)
_DATED = re.compile(r"\d{4}-\d{2}-\d{2}")
_START = re.compile(r"^mcp-coder hub (\S+)")
_RESET = re.compile(
    r"rate limit hit.*reset at (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) UTC"
)


@dataclass(frozen=True)
class Record:
    """First line of one ``hub.log`` record; ``ts`` is timezone-aware."""

    ts: datetime
    level: str
    logger: str
    message: str


def parse_record(raw: str, path: Path, skipped: Skipped) -> Record | None:
    """Parse one line of ``hub.log``.

    Args:
        raw: The line.
        path: The log file.
        skipped: Records why a line that starts with a date gives no record.

    Returns:
        The record, or ``None`` for a left-out line and for lines without a
        date (tracebacks and other continuations).
    """
    match = _LINE.match(raw.rstrip("\r\n"))
    if match is None:
        if _DATED.match(raw):
            skipped.add("unknown format", path)
        return None
    try:
        ts = datetime.strptime(match[1], "%Y-%m-%d %H:%M:%S").astimezone()
    except ValueError:
        skipped.add("unreadable timestamp", path)
        return None
    return Record(ts, match[2], match[3], match[4])


def exhausted_windows(records: list[Record]) -> list[tuple[datetime, float]]:
    """Return ``(first hit, minutes the budget lasted)`` per exhausted window."""
    first_hit: dict[datetime, datetime] = {}
    for rec in records:
        match = _RESET.search(rec.message)
        if match is not None:
            reset = datetime.strptime(match[1], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
            first_hit.setdefault(reset, rec.ts)
    return [
        (hit, (hit - (reset - timedelta(hours=1))).total_seconds() / 60)
        for reset, hit in sorted(first_hit.items())
    ]


def problem_counts(records: list[Record]) -> Counter[str]:
    """Count warnings and errors, with numbers collapsed so that alike ones group."""
    return Counter(
        f"{rec.logger}: {re.sub(r'[0-9]+', 'N', rec.message)[:130]}"
        for rec in records
        if rec.level in {"WARNING", "ERROR"}
    )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Arguments (default: ``sys.argv[1:]``).

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    parser.add_argument("--days", type=float, default=2, help="look back N days")
    parser.add_argument("--top", type=int, default=12, help="rows of the problem list")
    args = parser.parse_args(argv)

    if not args.log.is_file():
        print(f"No hub log at {args.log}", file=sys.stderr)
        return 1
    skipped = Skipped()
    lines = (read_text(args.log, skipped) or "").split("\n")
    everything = [r for raw in lines if (r := parse_record(raw, args.log, skipped))]
    skipped.report()
    if not everything:
        seen = any(raw.strip() for raw in lines)
        problem = "Lines found but not readable" if seen else "No log records"
        print(f"{problem} in {args.log}", file=sys.stderr)
        return 1

    print("## Hub starts (last 5)")
    starts = [r for r in everything if _START.match(r.message)]
    for rec in starts[-5:]:
        print(f"  {rec.ts:%Y-%m-%d %H:%M}  {rec.message[:80]}")
    print(f"  last record: {everything[-1].ts:%Y-%m-%d %H:%M}")

    cutoff = datetime.now().astimezone() - timedelta(days=args.days)
    records = [r for r in everything if r.ts >= cutoff]
    print(f"\n## Budget windows found exhausted, last {args.days:g} days")
    print("  (whole account, not only the hub)")
    for hit, minutes in exhausted_windows(records):
        rate = f"{CORE_BUDGET / minutes:.0f}/min" if minutes > 0 else "-"
        print(f"  {hit:%m-%d %H:%M}  lasted {minutes:3.0f} min  = at least {rate}")

    print(f"\n## Warnings and errors, last {args.days:g} days")
    for text, count in problem_counts(records).most_common(args.top):
        print(f"  {count:5d}  {text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
