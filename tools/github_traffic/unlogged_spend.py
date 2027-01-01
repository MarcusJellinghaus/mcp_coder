"""Show when the GitHub budget was spent, split into logged and unlogged requests.

Reads the traffic log (``~/.mcp_coder/logs/github_traffic``, switched on with
``[github] traffic_log = true``). Every line carries the ``used`` counter
GitHub returned, which counts the requests of all processes and machines of the
account. A jump of ``used`` by more than one between two lines is spend that no
logging process made. A 304 answer costs nothing: it is shown apart from the
logged requests.

The last section books spend by second of the minute. An unlogged peak that the
logged column does not share points to a scheduled job elsewhere. Where both
peak together it says nothing: gaps are only timed next to logged lines.

Usage::

    python tools/github_traffic/unlogged_spend.py
    python tools/github_traffic/unlogged_spend.py --days 3 --bucket 30
    python tools/github_traffic/unlogged_spend.py --hours 2 --resource search
"""

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from _log_input import (  # type: ignore[import-not-found]  # noqa: E402
    Skipped,
    read_text,
)

DEFAULT_DIR = Path.home() / ".mcp_coder" / "logs" / "github_traffic"
# GitHub's reset value drifts by a second or so between responses of one window.
RESET_TOLERANCE_S = 5
# Lines further apart do not tell in which second the requests between them ran.
RHYTHM_MAX_GAP_S = 5
RHYTHM_SLOT_S = 5


@dataclass(frozen=True)
class Request:
    """One traffic-log line with rate-limit headers."""

    ts: datetime
    token: str
    process: str
    resource: str
    used: int
    reset: int
    cost: int  # budget the request took: 0 for a 304 answer, else 1


@dataclass
class Window:
    """Spend of one budget window, per time slot."""

    reset: int
    before_first: int = 0
    spent: int = 0
    logged: Counter[datetime] = field(default_factory=Counter)
    unlogged: Counter[datetime] = field(default_factory=Counter)
    processes: Counter[str] = field(default_factory=Counter)
    tokens: Counter[str] = field(default_factory=Counter)
    not_modified: Counter[datetime] = field(default_factory=Counter)


def parse_line(raw: str, path: Path, skipped: Skipped) -> Request | None:
    """Parse one traffic-log line.

    Only the first 12 fields are read: the log format grows by appending fields.

    Args:
        raw: Line of a ``github_requests_<date>.log`` file.
        path: That file.
        skipped: Records why a line that is not blank gives no request.

    Returns:
        The request, or ``None`` for a blank or left-out line.
    """
    if not raw.strip():
        return None
    parts = raw.rstrip("\r\n").split(" | ")
    try:
        ts = datetime.fromisoformat(parts[0])
    except ValueError:
        ts = None
    if ts is None or ts.tzinfo is None:
        skipped.add("unreadable timestamp", path)
        return None
    if len(parts) == 8:
        # The old format has no ``used`` counter.
        skipped.add("old 8-field format", path, expected=True)
        return None
    if len(parts) < 12:
        skipped.add("wrong number of fields", path)
        return None
    # isdecimal, not isdigit: int() rejects digits such as superscripts.
    if not all(value == "-" or value.isdecimal() for value in parts[8:10]):
        skipped.add("unreadable used or reset", path)
        return None
    if "-" in parts[8:10]:
        skipped.add("no rate-limit headers", path, expected=True)
        return None
    return Request(
        ts=ts,
        token=parts[3],
        process=f"{parts[4] or '(library caller)'} {parts[1]}:{parts[2]}",
        resource=parts[7].split(" ")[0],
        used=int(parts[8]),
        reset=int(parts[9]),
        cost=0 if parts[6] == "304" else 1,
    )


def slot_of(ts: datetime, minutes: int) -> datetime:
    """Return the start of the ``minutes``-long slot (at most 60) holding ``ts``."""
    return ts.replace(minute=ts.minute - ts.minute % minutes, second=0, microsecond=0)


def group_by_reset(requests: list[Request]) -> list[list[Request]]:
    """Group requests of one resource into budget windows.

    Args:
        requests: Requests of one resource.

    Returns:
        Groups ordered by reset time, each ordered by the ``used`` counter:
        lines of parallel requests can land in the log out of order. Of lines
        with the same counter the paying one comes first, so a 304 answer is
        not taken for the request that raised it.
    """
    groups: list[list[Request]] = []
    for req in sorted(requests, key=lambda r: r.reset):
        if groups and req.reset - groups[-1][0].reset <= RESET_TOLERANCE_S:
            groups[-1].append(req)
        else:
            groups.append([req])
    return [sorted(group, key=lambda r: (r.used, -r.cost, r.ts)) for group in groups]


def unlogged_rhythm(requests: list[Request]) -> Counter[int]:
    """Book unlogged spend by second of the minute.

    Args:
        requests: Requests of one resource.

    Returns:
        Unlogged requests per start second of a slot. Only gaps between lines
        at most ``RHYTHM_MAX_GAP_S`` apart count; longer ones have no known time.
    """
    slots: Counter[int] = Counter()
    for group in group_by_reset(requests):
        for before, after in pairwise(group):
            missing = after.used - before.used - after.cost
            apart = abs((after.ts - before.ts).total_seconds())
            if missing > 0 and apart <= RHYTHM_MAX_GAP_S:
                slots[after.ts.second - after.ts.second % RHYTHM_SLOT_S] += missing
    return slots


def build_windows(requests: list[Request], minutes: int) -> list[Window]:
    """Split the spend of each budget window into logged and unlogged requests.

    Args:
        requests: Requests of one resource.
        minutes: Slot length.

    Returns:
        Windows ordered by reset time. Unlogged spend is booked in the slot of
        the line that revealed it.
    """
    windows = []
    for group in group_by_reset(requests):
        window = Window(reset=group[0].reset)
        highest: int | None = None
        for req in group:
            slot = slot_of(req.ts, minutes)
            if req.cost:
                window.logged[slot] += req.cost
                window.processes[req.process] += 1
                window.tokens[req.token] += 1
            else:
                window.not_modified[slot] += 1
            if highest is None:
                window.before_first = max(req.used - req.cost, 0)
            elif (missing := req.used - highest - req.cost) > 0:
                window.unlogged[slot] += missing
            highest = req.used
        window.spent = highest or 0
        windows.append(window)
    return windows


def print_window(window: Window) -> None:
    """Print one window: summary, processes and spend per slot."""
    end = datetime.fromtimestamp(window.reset).astimezone()
    logged = sum(window.logged.values())
    share = f"{logged / window.spent:.0%}" if window.spent else "-"
    print(
        f"\n## Window ending {end:%m-%d %H:%M:%S}: spent {window.spent}, "
        f"logged {logged} ({share}), "
        f"304 answers {sum(window.not_modified.values())}"
    )
    print(f"  tokens: {', '.join(f'{t} {n}' for t, n in window.tokens.most_common())}")
    for process, count in window.processes.most_common(5):
        print(f"  {count:5d}  {process}")
    print(f"  {'slot':11s} {'logged':>7s} {'unlogged':>9s} {'304':>5s}")
    print(f"  {'before':11s} {'':>7s} {window.before_first:9d}")
    # Keys of the three counters: a slot may hold only one kind.
    for slot in sorted({*window.logged, *window.unlogged, *window.not_modified}):
        print(
            f"  {slot:%m-%d %H:%M} {window.logged[slot]:7d} {window.unlogged[slot]:9d}"
            f" {window.not_modified[slot]:5d}"
        )


def print_rhythm(requests: list[Request]) -> None:
    """Print logged and unlogged spend by second of the minute."""
    slots = unlogged_rhythm(requests)
    logged = Counter(
        r.ts.second - r.ts.second % RHYTHM_SLOT_S for r in requests if r.cost
    )
    total = sum(slots.values())
    print(f"\n## Spend by second of the minute ({total} unlogged requests timed)")
    print("  unlogged spend is only seen next to logged lines: compare the columns")
    print(f"  {'sec':3s} {'logged':>7s} {'unlogged':>9s}")
    for second in range(0, 60, RHYTHM_SLOT_S):
        share = slots[second] / total if total else 0
        print(
            f"  :{second:02d} {logged[second]:7d} {slots[second]:9d}"
            f" {share:4.0%} {'#' * round(share * 60)}"
        )


def read_requests(folder: Path, days: int, skipped: Skipped) -> list[Request]:
    """Read the last ``days`` daily files; empty when there are none."""
    requests = []
    for path in sorted(folder.glob("github_requests_*.log"))[-days:]:
        lines = (read_text(path, skipped) or "").split("\n")
        requests += [r for raw in lines if (r := parse_line(raw, path, skipped))]
    return requests


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Arguments (default: ``sys.argv[1:]``).

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="log folder")
    parser.add_argument("--days", type=int, default=2, help="last N daily files")
    parser.add_argument("--resource", default="core", help="core, search or graphql")
    parser.add_argument(
        "--bucket", type=int, default=10, choices=[5, 10, 15, 30, 60], help="minutes"
    )
    parser.add_argument("--hours", type=float, help="only the last N hours")
    args = parser.parse_args(argv)

    skipped = Skipped()
    requests = read_requests(args.dir, args.days, skipped)
    if not requests:
        known = skipped.count(expected=True)
        if skipped.count(expected=False, kind="line"):
            print(f"Lines found but not readable in {args.dir}", file=sys.stderr)
            skipped.report()
        elif known:
            print(
                f"{known} lines found, none usable "
                f"({skipped.reasons(expected=True)}) in {args.dir}",
                file=sys.stderr,
            )
            # An unreadable file is not part of the message above.
            if skipped.count(expected=False):
                skipped.report()
        else:
            print(f"No traffic-log lines in {args.dir}", file=sys.stderr)
            skipped.report()
        return 1
    skipped.report()
    requests = [r for r in requests if r.resource == args.resource]
    if args.hours is not None:
        cutoff = datetime.now().astimezone() - timedelta(hours=args.hours)
        requests = [r for r in requests if r.ts >= cutoff]
    logged = sum(r.cost for r in requests)
    print(
        f"# {args.resource}: {logged} logged requests, "
        f"{len(requests) - logged} answered with 304"
    )
    for window in build_windows(requests, args.bucket):
        print_window(window)
    print_rhythm(requests)
    return 0


if __name__ == "__main__":
    sys.exit(main())
