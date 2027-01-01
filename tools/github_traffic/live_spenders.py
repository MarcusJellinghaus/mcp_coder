"""Watch who spends the GitHub budget right now, from this machine and elsewhere.

Every few seconds reads the account's ``used`` counter and prints the spend, how
much of it the traffic log explains, and the I/O of this machine's processes
connected to GitHub. Unlogged spend that moves with a process's I/O is that
process; unlogged spend without local I/O comes from another machine. Bursts
once a minute point to a scheduled job.

``gh`` never writes to the traffic log, so its runs are listed with the process
that started them.

Also lists running mcp-coder and MCP server processes with their start time: a
process reads ``traffic_log`` from ``config.toml`` once, so one started before
the log was switched on never appears in the traffic log. Only after a config
that could not be read does it try again (mcp-workspace#542).

Needs an authenticated ``gh``. Each budget read costs one request.

Usage::

    python tools/github_traffic/live_spenders.py
    python tools/github_traffic/live_spenders.py --seconds 120 --every 10
"""

import argparse
import os
import re
import socket
import sys
import time
from collections import Counter
from datetime import datetime

import psutil
from unlogged_spend import (  # type: ignore[import-not-found]
    DEFAULT_DIR,
    RESET_TOLERANCE_S,
    Request,
    Skipped,
    read_requests,
)

from mcp_coder.utils.subprocess_runner import execute_command

_API_HOST = "api.github.com"
# github.com's own range; the API may also answer from the resolved addresses.
_GITHUB_PREFIX = "140.82."
_OWN_TOOLS = re.compile(r"mcp[-_]coder|mcp[-_]workspace", re.IGNORECASE)
_SAMPLE_PAUSE_S = 0.5


def parse_budget(headers: str) -> tuple[int, int] | None:
    """Read ``(used, reset)`` from HTTP response headers.

    Args:
        headers: Text starting with the headers, as ``gh api -i`` prints it.

    Returns:
        The two counters, or ``None`` if a header is missing.
    """
    values = {}
    for name in ("used", "reset"):
        match = re.search(rf"(?im)^x-ratelimit-{name}:\s*(\d+)", headers)
        if match is None:
            return None
        values[name] = int(match[1])
    return values["used"], values["reset"]


def read_budget(quiet: bool = False) -> tuple[int, int] | None:
    """Return the account's current ``(used, reset)``; print why when unavailable.

    Args:
        quiet: Print only a failure, not the counters.

    Returns:
        The counters, or ``None`` when they could not be read.
    """
    result = execute_command(["gh", "api", "-i", "/user"], timeout_seconds=15)
    budget = parse_budget(result.stdout)
    if budget is None:
        reason = result.stderr.strip() or result.execution_error or "no headers"
        print(f"  budget not readable: {reason[:200]}")
        return None
    if not quiet:
        end = datetime.fromtimestamp(budget[1])
        print(f"  {datetime.now():%H:%M:%S}  used {budget[0]}, resets {end:%H:%M:%S}")
    return budget


def github_addresses() -> set[str]:
    """Return the addresses the API host resolves to; empty when DNS fails."""
    try:
        return {str(i[4][0]) for i in socket.getaddrinfo(_API_HOST, 443)}
    except OSError:
        return set()


def connected_pids(addresses: set[str]) -> set[int]:
    """Return the ids of processes with a connection to GitHub."""
    return {
        conn.pid
        for conn in psutil.net_connections(kind="tcp")
        if conn.pid
        and conn.raddr
        and (conn.raddr.ip in addresses or conn.raddr.ip.startswith(_GITHUB_PREFIX))
    }


def io_bytes(pid: int) -> int | None:
    """Return the bytes a process moved so far; ``None`` when not accessible.

    On Windows this includes socket traffic, so a busy client keeps growing
    and an idle keep-alive connection does not.
    """
    try:
        counters = psutil.Process(pid).io_counters()
    except psutil.Error:
        return None
    return int(
        counters.read_bytes + counters.write_bytes + getattr(counters, "other_bytes", 0)
    )


def spent_between(before: tuple[int, int], after: tuple[int, int]) -> int | None:
    """Return the requests others made between two budget reads.

    Args:
        before: Earlier ``(used, reset)``.
        after: Later ``(used, reset)``; its own request is not counted.

    Returns:
        The number of requests, or ``None`` when the budget window changed.
    """
    # Two windows can be open at once, so the reset can also move back.
    if abs(after[1] - before[1]) > RESET_TOLERANCE_S:
        return None
    return max(after[0] - before[0] - 1, 0)


def logged_between(
    requests: list[Request], before: tuple[int, int], after: tuple[int, int]
) -> tuple[int, int]:
    """Count the logged ``core`` requests between two budget reads.

    Args:
        requests: Lines of the traffic log.
        before: Earlier ``(used, reset)``.
        after: Later ``(used, reset)`` of the same window.

    Returns:
        Paying requests and 304 answers whose counter lies between the two
        reads. A 304 answer does not raise the counter, so it may equal the
        earlier read's.
    """
    costs = [
        req.cost
        for req in requests
        if req.resource == "core"
        and abs(req.reset - after[1]) <= RESET_TOLERANCE_S
        and before[0] + req.cost <= req.used < after[0]
    ]
    return sum(costs), len(costs) - sum(costs)


def note_gh_runs(runs: dict[int, str]) -> None:
    """Add ``gh`` processes not seen before, with the process that started them."""
    for proc in psutil.process_iter(["name"]):
        if proc.pid in runs or str(proc.info["name"]).lower() not in {"gh", "gh.exe"}:
            continue
        try:
            parent = proc.parent()
            if parent is not None and parent.pid == os.getpid():
                continue
            started_by = describe(parent.pid) if parent else "(parent ended)"
        except psutil.Error:
            started_by = "(not accessible)"
        runs[proc.pid] = f"{describe(proc.pid)}\n           by {started_by}"


def watch(
    seconds: float, every: float, gh_runs: dict[int, str]
) -> tuple[Counter[int], int]:
    """Print spend and I/O of connected processes every few seconds.

    Args:
        seconds: Total time.
        every: Seconds between two budget reads.
        gh_runs: Filled with a description per ``gh`` process seen.

    Returns:
        Samples per process id in which it was connected, and all samples.
    """
    addresses = github_addresses()
    seen: Counter[int] = Counter()
    samples = 0
    total = 0
    total_logged = 0
    total_not_modified = 0
    last_io: dict[int, int | None] = {}
    budget = read_budget()
    # Every step reads the whole log again, so only the last read is reported.
    last: Skipped | None = None
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        step_end = time.monotonic() + every
        while time.monotonic() < step_end:
            samples += 1
            for pid in connected_pids(addresses):
                seen[pid] += 1
                last_io.setdefault(pid, io_bytes(pid))
            note_gh_runs(gh_runs)
            time.sleep(_SAMPLE_PAUSE_S)
        now = read_budget(quiet=True)
        spent = spent_between(budget, now) if budget and now else None
        logged = 0
        if budget and now and spent is not None:
            last = Skipped()
            requests = read_requests(DEFAULT_DIR, 1, last)
            logged, not_modified = logged_between(requests, budget, now)
            total_not_modified += not_modified
        total += spent or 0
        total_logged += logged
        moved = []
        for pid, old in last_io.items():
            new = io_bytes(pid)
            if old is not None and new is not None:
                moved.append(f"{pid}:{(new - old) / 1024:.0f}")
            last_io[pid] = new
        shown = "?" if spent is None else str(spent)
        print(
            f"  {datetime.now():%H:%M:%S}  spent by others {shown:>4s}"
            f"  logged {logged:4d}   I/O in KiB {' '.join(moved)}"
        )
        budget = now or budget
    elapsed = time.monotonic() - start
    print(
        f"  total {total} in {elapsed:.0f} s = {total / elapsed * 60:.0f}/min, "
        f"logged {total_logged}, unlogged {total - total_logged}, "
        f"304 answers {total_not_modified}"
    )
    if last is None:
        print(
            "Traffic log not read: no two budget reads of one window",
            file=sys.stderr,
        )
    else:
        last.report()
    return seen, samples


def describe(pid: int) -> str:
    """Return start time, name and script arguments of a process."""
    try:
        proc = psutil.Process(pid)
        started = datetime.fromtimestamp(proc.create_time())
        # Only the start of the command line: later arguments can hold secrets.
        args = " ".join(proc.cmdline()[1:5])[:110]
        return f"started {started:%m-%d %H:%M}  {proc.name()}  {args}"
    except psutil.Error:
        return "(ended or not accessible)"


def print_own_processes() -> None:
    """List running mcp-coder and mcp-workspace processes."""
    print("\n## Running mcp-coder / mcp-workspace processes")
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        name = str(proc.info["name"] or "").lower()
        head = " ".join((proc.info["cmdline"] or [])[1:4])
        # The .exe launchers only wrap a python process of the same command.
        if name.startswith("python") and _OWN_TOOLS.search(head):
            print(f"  {proc.info['pid']:>6}  {describe(proc.info['pid'])}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Arguments (default: ``sys.argv[1:]``).

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--seconds", type=float, default=60, help="sampling time")
    parser.add_argument(
        "--every", type=float, default=5, help="seconds between budget reads"
    )
    args = parser.parse_args(argv)

    print("## Account budget (core)")
    gh_runs: dict[int, str] = {}
    seen, samples = watch(args.seconds, args.every, gh_runs)

    print(f"\n## Local processes connected to GitHub ({samples} samples)")
    for pid, count in seen.most_common():
        print(f"  {count:4d}x {pid:>6}  {describe(pid)}")
    if not seen:
        print("  none")
    print(f"\n## gh runs seen ({len(gh_runs)})")
    for pid, text in gh_runs.items():
        print(f"  {pid:>6}  {text}")
    print_own_processes()
    return 0


if __name__ == "__main__":
    sys.exit(main())
