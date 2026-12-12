"""BranchInfoBar PR-fetch race and stale-worker tests for ICoderApp."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.icoder.services.branch_info_service import BranchInfoService
from mcp_coder.icoder.ui.app import ICoderApp
from mcp_coder.icoder.ui.widgets.branch_info_bar import BranchInfoBar
from tests.icoder.ui._branch_info_helpers import (
    _branch_zone,
    _make_branch_info,
    _make_runtime_info,
)

pytestmark = pytest.mark.textual_integration


async def test_pr_result_dropped_when_toggle_flipped_off_during_refresh_pr_button_fetch(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Refresh-PR worker drops its result if toggle was flipped off mid-fetch."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")

    def fetch_pr_with_toggle_off(self: BranchInfoService, _issue: int) -> int:
        # Mid-call: user toggles off, bumping the generation.
        self.set_pr_enabled(False)
        return 42

    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_pr", fetch_pr_with_toggle_off),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            # Toggle PR on first
            await pilot.click("#branch-toggle-pr")
            await pilot.pause(delay=0.3)
            # Now click refresh-PR; the patched fetch_pr will toggle off mid-way
            await pilot.click("#branch-refresh-pr")
            await pilot.pause(delay=0.5)
            # PR zone must NOT show "PR #42" — toggle is off, gen mismatched
            assert "PR #42" not in _branch_zone(app, "pr")
            assert _branch_zone(app, "pr") == "—"


async def test_branch_change_kicks_pr_fetch(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """When branch changes during a quick tick and toggle is on, PR fetch fires."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)

    pr_calls: list[int] = []

    def record_pr(self: BranchInfoService, issue_number: int) -> int:
        pr_calls.append(issue_number)
        return 99

    with (
        patch.object(
            BranchInfoService,
            "fetch_info",
            return_value=_make_branch_info(branch="main", issue_number=None),
        ),
        patch.object(
            BranchInfoService,
            "fetch_branch_only",
            return_value=_make_branch_info(
                branch="123-foo", issue_number=123, issue_title="Foo"
            ),
        ),
        patch.object(BranchInfoService, "fetch_pr", record_pr),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            # Toggle PR on so branch-change triggers PR fetch
            app._branch_service.set_pr_enabled(True)
            # Drive the quick tick directly
            app._tick_branch_quick()
            await pilot.pause(delay=0.5)
            assert 123 in pr_calls


async def test_pr_fetch_race_stale_result_dropped(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Stale PR worker result (from generation A) is dropped after toggle off+on+refresh."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")

    block = threading.Event()
    call_count = {"n": 0}

    def fetch_pr_blocking(self: BranchInfoService, _issue: int) -> int:
        call_count["n"] += 1
        n = call_count["n"]
        if n == 1:
            block.wait(timeout=5)
            return 42
        return 99

    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_pr", fetch_pr_blocking),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            # Toggle on, then launch worker A (blocks) via the refresh-PR handler
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.2)
            app.on_branch_info_bar_refresh_pr(BranchInfoBar.RefreshPR())
            await pilot.pause(delay=0.2)
            # Toggle off (gen bumps, in_flight cleared), then on
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.1)
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.1)
            # Launch worker B → PR #99
            app.on_branch_info_bar_refresh_pr(BranchInfoBar.RefreshPR())
            await pilot.pause(delay=0.5)
            # Worker B's result wins
            assert _branch_zone(app, "pr") == "PR #99"
            # Unblock worker A; its stale result must NOT replace #99
            block.set()
            await pilot.pause(delay=0.5)
            assert _branch_zone(app, "pr") == "PR #99"


async def test_pr_fetch_race_via_2s_tick_dropped_on_toggle_off(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """A PR worker spawned by the 2s tick is invalidated by a subsequent toggle-off."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="123-foo", issue_number=123, issue_title="Foo")

    block = threading.Event()

    def blocking_fetch_pr(self: BranchInfoService, _issue: int) -> int:
        block.wait(timeout=5)
        return 42

    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_pr", blocking_fetch_pr),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            app._branch_service.set_pr_enabled(True)
            # Drive the 2s tick: branch changes (None → 123-foo), kicks PR fetch
            app._tick_branch_quick()
            await pilot.pause(delay=0.3)
            # User toggles PR off via the handler (which re-renders)
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.1)
            block.set()
            await pilot.pause(delay=0.5)
            # PR zone must remain "—" (toggle off + worker dropped via gen check)
            assert _branch_zone(app, "pr") == "—"
            assert app._last_pr_number is None


async def test_pr_result_none_clears_stale_pr_number(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """A successful PR worker returning ``None`` clears the previously stored PR.

    Regression for the bug where ``_apply_branch_state`` only wrote the PR
    number when it was non-None — so a refresh after the PR was deleted left
    the bar showing the stale ``PR #N``.
    """
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")

    pr_results: list[int | None] = [77, None]

    def fetch_pr(self: BranchInfoService, _issue: int) -> int | None:
        return pr_results.pop(0)

    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_pr", fetch_pr),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            # Toggle PR on → first fetch returns 77.
            await pilot.click("#branch-toggle-pr")
            await pilot.pause(delay=0.3)
            assert app._last_pr_number == 77
            assert _branch_zone(app, "pr") == "PR #77"
            # Refresh-PR → second fetch returns None.
            await pilot.click("#branch-refresh-pr")
            await pilot.pause(delay=0.5)
            assert app._last_pr_number is None
            assert _branch_zone(app, "pr") == "PR —"


async def test_stale_pr_worker_exception_does_not_set_failed_flag(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Stale PR worker that raises must not mutate ``_branch_failed``.

    Regression for the bug where ``_branch_failed.add('pr')`` ran before the
    generation-token check, so an invalidated worker still flipped the flag
    that belongs to a fresher generation.
    """
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")

    block = threading.Event()

    def fetch_pr_blocking_then_raise(
        self: BranchInfoService, _issue: int
    ) -> int | None:
        block.wait(timeout=5)
        raise RuntimeError("network down")

    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_pr", fetch_pr_blocking_then_raise),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            # Toggle PR on (gen=1, worker A in flight, blocked).
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.2)
            # Toggle off (gen=2). Worker A is now stale.
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.1)
            # Unblock worker A → it raises, but is stale → must exit silently.
            block.set()
            await pilot.pause(delay=0.5)
            assert "pr" not in app._branch_failed


async def test_stale_pr_worker_success_does_not_mutate_state(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Stale PR worker that succeeds must not write ``_last_pr_number``.

    Sibling to ``test_pr_fetch_race_stale_result_dropped`` — verifies the
    stale-worker exit path leaves all UI state untouched, not just the
    rendered PR zone.
    """
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")

    block = threading.Event()

    def fetch_pr_blocking(self: BranchInfoService, _issue: int) -> int:
        block.wait(timeout=5)
        return 42

    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_pr", fetch_pr_blocking),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            # Toggle PR on (gen=1, worker A blocked).
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.2)
            # Toggle off (gen=2). Worker A is stale.
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.1)
            assert app._last_pr_number is None
            # Unblock worker A → its 42 result must NOT be written.
            block.set()
            await pilot.pause(delay=0.5)
            assert app._last_pr_number is None
            assert "pr" not in app._branch_loading
            assert "pr" not in app._branch_failed


async def test_toggle_on_while_worker_in_flight_does_not_duplicate(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Toggle-on path is guarded by ``begin_pr_fetch`` like refresh-PR.

    Spawn worker A via the refresh-PR button (which sets ``_pr_in_flight``),
    then immediately toggle PR on/off/on. The toggle-on with a worker still
    in flight must not spawn a duplicate worker.
    """
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")

    block = threading.Event()
    pr_call_count = {"n": 0}

    def fetch_pr_blocking(self: BranchInfoService, _issue: int) -> int:
        pr_call_count["n"] += 1
        block.wait(timeout=5)
        return 77

    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_pr", fetch_pr_blocking),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            # Toggle PR on → first worker (gen=1, in_flight=True).
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())
            await pilot.pause(delay=0.2)
            assert pr_call_count["n"] == 1
            # User clicks toggle (now off) then toggle (now on) again before
            # worker A finishes. Toggle-off resets _pr_in_flight=False, so
            # the next toggle-on is allowed to spawn a fresh worker — but
            # only one. After toggle-on, _pr_in_flight is True again, so a
            # repeated toggle-on attempt (after another off+on) while the
            # second worker is in flight must NOT add a third worker.
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())  # off
            await pilot.pause(delay=0.05)
            app.on_branch_info_bar_toggle_pr(BranchInfoBar.TogglePR())  # on (gen=3)
            await pilot.pause(delay=0.2)
            assert pr_call_count["n"] == 2
            # Now drive a refresh-PR while worker B is still blocked: it must
            # be rejected by begin_pr_fetch and not spawn a third worker.
            app.on_branch_info_bar_refresh_pr(BranchInfoBar.RefreshPR())
            await pilot.pause(delay=0.2)
            assert pr_call_count["n"] == 2
            block.set()
            await pilot.pause(delay=0.5)
