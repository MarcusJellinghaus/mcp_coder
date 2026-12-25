"""Opt-in real-data probe: one hub snapshot from the user's own data.

Builds the engine over the user's ``config.toml``, vscodeclaude sessions file
and issue cache (with a temporary ``hub.json``), prints the rows as the hub
shows them and compares them against the ``STATUS_ROWS`` global fact — the rows
``vscodeclaude status`` shows. Like ``vscodeclaude status``, the run writes the
shared issue cache.

Run it through MCP:
``run_pytest_check(markers=["hub_probe_integration"],
env_vars={"MCP_CODER_HUB_PROBE": "1"}, extra_args=["-n", "0", "-s"],
timeout_seconds=900)``. Without ``MCP_CODER_HUB_PROBE=1`` it skips, also under
``-m hub_probe_integration``, because some runners select every marker.
"""

from __future__ import annotations

import os
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest

from mcp_coder.hub.core.app import build_engine
from mcp_coder.hub.core.model import HubSnapshot, IssueKey, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import STATUS_ROWS
from mcp_coder.hub.core.settings import default_settings_path
from mcp_coder.utils.user_config import get_config_file_path, get_config_values
from mcp_coder.workflows.vscodeclaude.config import load_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.types import SessionAction, StatusRow

pytestmark = pytest.mark.hub_probe_integration

PROBE_ENV = "MCP_CODER_HUB_PROBE"
WAIT_SECONDS = 600
"""Bounded wait for the compared snapshot; below the 900 s run_pytest_check timeout."""

ISSUE_CACHE = "issue_cache"
SESSIONS = "sessions"
DUPLICATE_SESSIONS = "close the extra sessions"

_CLOSED_SESSION_TEXTS = (
    "reopens automatically",
    "double-click Session to reopen",
    "folder removed",
    "remove folder (right-click)",
    "commit/push or discard changes",
    "push or drop local commits/stash",
    "on hold",
)

ALLOWED_NEXT_ACTIONS: dict[str, tuple[str, ...]] = {
    "create": ("your turn", "queued", "ready to merge"),
    "create_untrusted": ("your turn: review only",),
    "needs_branch": ("link a branch",),
    "awaiting_merge": (
        "waiting for merge",
        "ready to merge",
        "bot will",
        "resolve merge conflict",
        "fix failing CI",
        "review follow-up needed",
        "behind base",
        "your turn: answer or approve",
        "waiting for @",
        "on hold",
    ),
    SessionAction.KEEP_ACTIVE: (
        "continue in VS Code",
        "merged —",
        "closed —",
        "status moved on —",
        "new problem —",
    ),
    SessionAction.INVESTIGATE_ZOMBIE: ("close the stray VS Code window",),
    SessionAction.REMOVE_MISSING: ("nothing to do", "new session starts shortly"),
    SessionAction.RESTART: _CLOSED_SESSION_TEXTS,
    SessionAction.DELETE: _CLOSED_SESSION_TEXTS,
    SessionAction.HOLD: ("on hold",),
    SessionAction.SKIP: (
        *_CLOSED_SESSION_TEXTS,
        "session skipped",
        "old session blocks",
    ),
}
"""Next-action prefixes the hub may show for each ``StatusRow.kind``."""


def _skip_without_user_data() -> None:
    if os.environ.get(PROBE_ENV) != "1":
        pytest.skip(f"real-data probe: set {PROBE_ENV}=1 to run it")
    if not get_config_file_path().exists():
        pytest.skip(f"real-data probe: no config.toml at {get_config_file_path()}")
    try:
        load_vscodeclaude_config()
        token = get_config_values([("github", "token", None)])[("github", "token")]
    except ValueError as exc:
        pytest.skip(f"real-data probe: {exc}")
    if not token:
        pytest.skip("real-data probe: no GitHub token configured")


def _file_signature(path: Path) -> tuple[bool, int, int]:
    if not path.exists():
        return (False, 0, 0)
    stat = path.stat()
    return (True, stat.st_mtime_ns, stat.st_size)


def _is_target(snapshot: HubSnapshot, issue_cache_ok_at: datetime | None) -> bool:
    """Whether a ``sessions`` run that started after ``issue_cache_ok_at`` published it."""
    if issue_cache_ok_at is None:
        return False
    sessions = snapshot.sources.get(SESSIONS)
    if sessions is None or sessions.last_started is None or sessions.last_ok is None:
        return False
    return sessions.last_ok >= sessions.last_started >= issue_cache_ok_at


def _row_line(row: RowView) -> str:
    status = row.status.short if row.status is not None else "-"
    selected = ", ".join(row.selected_by) or "-"
    return (
        f"#{row.key[1]}  {row.repo_name}  {status}  | {row.next_action}  | {selected}"
    )


def _print_snapshot(snapshot: HubSnapshot) -> None:
    """Print rows with why-lines, the footer and the ``sessions`` run time."""
    print()
    print(f"Hub snapshot taken at {snapshot.taken_at.isoformat()}")
    for row in snapshot.rows:
        print(_row_line(row))
        for why in row.why:
            print(f"    {why}")
    print("Footer:")
    for item in snapshot.footer:
        print(f"  {item.text}")
    sessions = snapshot.sources.get(SESSIONS)
    if (
        sessions is not None
        and sessions.last_ok is not None
        and sessions.last_started is not None
    ):
        run_time = (sessions.last_ok - sessions.last_started).total_seconds()
        print(f"sessions run time: {run_time:.1f} s")


def _wait_for_target(
    snapshots: list[HubSnapshot], condition: threading.Condition
) -> HubSnapshot | None:
    deadline = time.monotonic() + WAIT_SECONDS
    issue_cache_ok_at: datetime | None = None
    seen = 0
    with condition:
        while True:
            for snapshot in snapshots[seen:]:
                if issue_cache_ok_at is None:
                    issue_cache = snapshot.sources.get(ISSUE_CACHE)
                    issue_cache_ok_at = (
                        issue_cache.last_ok if issue_cache is not None else None
                    )
                if _is_target(snapshot, issue_cache_ok_at):
                    return snapshot
            seen = len(snapshots)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            condition.wait(remaining)


def _expected_keys(
    snapshot: HubSnapshot, raw: tuple[StatusRow, ...]
) -> dict[IssueKey, StatusRow]:
    """``STATUS_ROWS`` rows with cached ``IssueData`` that occur once, by key."""
    canon = {key[0].casefold(): key[0] for key in snapshot.issues}
    keyed: list[tuple[IssueKey, StatusRow]] = []
    for status_row in raw:
        repo = canon.get(status_row.repo_full_name.casefold())
        if repo is not None:
            keyed.append(((repo, status_row.number), status_row))
    counts = Counter(key for key, _ in keyed)
    return {
        key: status_row
        for key, status_row in keyed
        if key in snapshot.issues and counts[key] == 1
    }


def test_real_data_probe(tmp_path: Path) -> None:
    _skip_without_user_data()
    user_hub = default_settings_path()
    before = _file_signature(user_hub)

    condition = threading.Condition()
    snapshots: list[HubSnapshot] = []

    def on_snapshot(snapshot: HubSnapshot) -> None:
        with condition:
            snapshots.append(snapshot)
            condition.notify_all()

    engine = build_engine(
        HubOptions(no_launch=True), on_snapshot, settings_path=tmp_path / "hub.json"
    )
    engine.start()
    try:
        target = _wait_for_target(snapshots, condition)
    finally:
        engine.stop()

    if target is None:
        last = snapshots[-1] if snapshots else None
        pytest.fail(
            f"no snapshot of a sessions run after the first issue_cache publish "
            f"within {WAIT_SECONDS} s; sources: {last.sources if last else None}"
        )
    _print_snapshot(target)

    errors = {
        name: state.last_error
        for name, state in target.sources.items()
        if state.last_error is not None
    }
    assert not errors
    assert _file_signature(user_hub) == before

    fact = target.global_facts.get(STATUS_ROWS)
    assert fact is not None
    raw: tuple[StatusRow, ...] = fact.value or ()
    expected = _expected_keys(target, raw)
    rows_by_key = {row.key: row for row in target.rows}
    missing = sorted(set(expected) - set(rows_by_key))
    assert not missing, f"STATUS_ROWS keys without a row: {missing}"

    duplicates = sorted(
        key for key in expected if rows_by_key[key].next_action == DUPLICATE_SESSIONS
    )
    if duplicates:
        print(f"duplicate sessions (not compared): {duplicates}")
    mismatches = {
        key: (rows_by_key[key].next_action, str(status_row.kind))
        for key, status_row in expected.items()
        if key not in duplicates
        and not rows_by_key[key].next_action.startswith(
            ALLOWED_NEXT_ACTIONS.get(str(status_row.kind), ())
        )
    }
    assert not mismatches, f"next action (hub, status row kind): {mismatches}"
