"""Show when the GitHub budget was spent, split into logged and unlogged requests.

Reads the traffic log (``~/.mcp_coder/logs/github_traffic``, switched on with
``[github] traffic_log = true``). Every line carries the ``used`` counter
GitHub returned, which counts the requests of all processes and machines of the
account. A jump of ``used`` by more than one between two lines is spend that no
logging process made.

Usage::

    python tools/github_traffic/unlogged_spend.py
    python tools/github_traffic/unlogged_spend.py --days 3 --bucket 30
"""

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

DEFAULT_DIR = Path.home() / ".mcp_coder" / "logs" / "github_traffic"
# GitHub's reset value drifts by a second or so between responses of one window.
RESET_TOLERANCE_S = 5


@dataclass(frozen=True)
class Request:
    """One traffic-log line with rate-limit headers."""

    ts: datetime
    process: str
    resource: str
    used: int
    reset: int


@dataclass
class Window:
    """Spend of one budget window, per time slot."""

    reset: int
    before_first: int = 0
    spent: int = 0
    logged: Counter[datetime] = field(default_factory=Counter)
    unlogged: Counter[datetime] = field(default_factory=Counter)
    processes: Counter[str] = field(default_factory=Counter)


def parse_line(raw: str) -> Request | None:
    """Parse one traffic-log line.

    Args:
        raw: Line of a ``github_requests_<date>.log`` file.

    Returns:
        The request, or ``None`` for lines without rate-limit headers and for
        the old 8-field format, which has no ``used`` counter.
    """
    parts = raw.rstrip("\n").split(" | ")
    if len(parts) != 12 or not (parts[8].isdigit() and parts[9].isdigit()):
        return None
    try:
        ts = datetime.fromisoformat(parts[0])
    except ValueError:
        return None
    return Request(
        ts=ts,
        process=f"{parts[4] or '(library caller)'} {parts[1]}:{parts[2]}",
        resource=parts[7].split(" ")[0],
        used=int(parts[8]),
        reset=int(parts[9]),
    )


def slot_of(ts: datetime, minutes: int) -> datetime:
    """Return the start of the ``minutes``-long slot (at most 60) holding ``ts``."""
    return ts.replace(minute=ts.minute - ts.minute % minutes, second=0, microsecond=0)


def build_windows(requests: list[Request], minutes: int) -> list[Window]:
    """Group requests of one resource into budget windows and split their spend.

    Args:
        requests: Requests of one resource.
        minutes: Slot length.

    Returns:
        Windows ordered by reset time. Unlogged spend is booked in the slot of
        the line that revealed it.
    """
    groups: list[list[Request]] = []
    for req in sorted(requests, key=lambda r: r.reset):
        if groups and req.reset - groups[-1][0].reset <= RESET_TOLERANCE_S:
            groups[-1].append(req)
        else:
            groups.append([req])

    windows = []
    for group in groups:
        window = Window(reset=group[0].reset)
        highest: int | None = None
        # Lines of parallel requests can land out of order: walk by counter.
        for req in sorted(group, key=lambda r: (r.used, r.ts)):
            slot = slot_of(req.ts, minutes)
            window.logged[slot] += 1
            window.processes[req.process] += 1
            if highest is None:
                window.before_first = max(req.used - 1, 0)
            elif req.used > highest + 1:
                window.unlogged[slot] += req.used - highest - 1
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
        f"logged {logged} ({share})"
    )
    for process, count in window.processes.most_common(5):
        print(f"  {count:5d}  {process}")
    print(f"  {'slot':11s} {'logged':>7s} {'unlogged':>9s}")
    print(f"  {'before':11s} {'':>7s} {window.before_first:9d}")
    for slot in sorted(window.logged):
        print(
            f"  {slot:%m-%d %H:%M} {window.logged[slot]:7d} {window.unlogged[slot]:9d}"
        )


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
    args = parser.parse_args(argv)

    files = sorted(args.dir.glob("github_requests_*.log"))[-args.days :]
    if not files:
        print(f"No traffic-log files in {args.dir}", file=sys.stderr)
        return 1
    requests = []
    for path in files:
        with path.open(encoding="utf-8", errors="replace") as fh:
            requests += [r for raw in fh if (r := parse_line(raw)) is not None]
    requests = [r for r in requests if r.resource == args.resource]
    print(f"# {args.resource}: {len(requests)} logged requests in {len(files)} files")
    for window in build_windows(requests, args.bucket):
        print_window(window)
    return 0


if __name__ == "__main__":
    sys.exit(main())
