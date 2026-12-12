"""BranchInfoBar integration tests for ICoderApp."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.icoder.services.branch_info_service import BranchInfoService
from mcp_coder.icoder.ui.app import ICoderApp
from mcp_coder.icoder.ui.widgets.branch_info_bar import BranchInfoBar, BranchInfoView
from mcp_coder.services.branch_info import BranchInfo
from tests.icoder.ui._branch_info_helpers import (
    _branch_zone,
    _make_branch_info,
    _make_runtime_info,
)

pytestmark = pytest.mark.textual_integration


async def test_branch_info_bar_present_in_compose(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """BranchInfoBar is composed into the app and queryable."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    with patch.object(
        BranchInfoService, "fetch_info", return_value=_make_branch_info()
    ):
        async with app.run_test() as pilot:
            await pilot.pause()
            bar = app.query_one(BranchInfoBar)
            assert bar is not None


async def test_initial_state_renders_loading_placeholder(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Before workers complete, the bar shows the '…' placeholder."""
    block = threading.Event()

    def slow_fetch(self: BranchInfoService) -> BranchInfo:
        block.wait(timeout=5)
        return _make_branch_info()

    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    with patch.object(BranchInfoService, "fetch_info", slow_fetch):
        async with app.run_test() as pilot:
            await pilot.pause()
            assert _branch_zone(app, "branch") == "…"
            block.set()
            await pilot.pause(delay=0.3)


async def test_refresh_issue_button_triggers_state_update(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Clicking the refresh-issue button updates the rendered branch zone."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="123-foo", issue_number=123, issue_title="Foo")
    with patch.object(BranchInfoService, "fetch_info", return_value=info):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            await pilot.click("#branch-refresh-issue")
            await pilot.pause(delay=0.3)
            assert "123-foo" in _branch_zone(app, "branch")


async def test_pr_button_disabled_off_dashes_pr_zone(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """With PR toggle off, the PR zone renders '—'."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")
    with patch.object(BranchInfoService, "fetch_info", return_value=info):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            assert _branch_zone(app, "pr") == "—"


async def test_toggle_pr_enables_lookup(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Clicking PR toggle flips the service flag and triggers a PR fetch."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")
    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_pr", return_value=77),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            await pilot.click("#branch-toggle-pr")
            await pilot.pause(delay=0.3)
            assert app._branch_service.pr_enabled is True
            assert _branch_zone(app, "pr") == "PR #77"


async def test_failed_fetch_shows_question_mark(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """A fetch_info exception leaves the issue zone in a failed state."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)

    def boom(self: BranchInfoService) -> BranchInfo:
        raise RuntimeError("network down")

    with patch.object(BranchInfoService, "fetch_info", boom):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            await pilot.click("#branch-refresh-issue")
            await pilot.pause(delay=0.5)
            assert "issue" in app._branch_failed


async def test_quick_tick_merges_into_prior_branch_info(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Quick-tick merge preserves issue title/label/cache_last_checked."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    full = _make_branch_info(
        branch="123-foo",
        issue_number=123,
        issue_title="T",
        status_label="status-04:plan-review",
    )
    quick = BranchInfo(
        is_git_repo=True,
        branch_name="123-foo",
        is_dirty=False,
        issue_number=123,
        issue_title=None,
        issue_status_label=None,
        cache_last_checked=None,
    )
    with (
        patch.object(BranchInfoService, "fetch_info", return_value=full),
        patch.object(BranchInfoService, "fetch_branch_only", return_value=quick),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            assert app._last_branch_info is not None
            assert app._last_branch_info.issue_title == "T"
            prior_cache = app._last_branch_info.cache_last_checked
            app._tick_branch_quick()
            await pilot.pause(delay=0.3)
            assert app._last_branch_info is not None
            assert app._last_branch_info.issue_title == "T"
            assert app._last_branch_info.issue_status_label == "status-04:plan-review"
            assert app._last_branch_info.cache_last_checked == prior_cache


async def test_quick_tick_skipped_while_busy(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """begin_quick_tick False → fetch_branch_only is not called."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    quick = _make_branch_info(branch="main")
    with (
        patch.object(BranchInfoService, "fetch_info", return_value=quick),
        patch.object(
            BranchInfoService, "fetch_branch_only", return_value=quick
        ) as quick_mock,
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            quick_mock.reset_mock()
            # Force the busy flag on, then try to drive a quick tick.
            app._branch_service._quick_tick_busy = True
            app._tick_branch_quick()
            await pilot.pause(delay=0.3)
            assert quick_mock.call_count == 0


async def test_full_tick_skipped_while_busy(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """begin_full_tick False → fetch_info is not called by the full worker."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="main")
    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info) as fetch_mock,
        patch.object(BranchInfoService, "fetch_branch_only", return_value=info),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            fetch_mock.reset_mock()
            app._branch_service._full_tick_busy = True
            app._tick_branch_full()
            await pilot.pause(delay=0.3)
            assert fetch_mock.call_count == 0


async def test_quick_and_full_ticks_run_in_parallel(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Quick-tick busy must not block the full tick from running."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="main")
    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info) as fetch_mock,
        patch.object(BranchInfoService, "fetch_branch_only", return_value=info),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            fetch_mock.reset_mock()
            app._branch_service._quick_tick_busy = True
            app._tick_branch_full()
            await pilot.pause(delay=0.3)
            assert fetch_mock.call_count >= 1


async def test_render_diff_skips_unchanged_view(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """Identical consecutive renders must not call update_state twice."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="main", issue_number=None)
    with (
        patch.object(BranchInfoService, "fetch_info", return_value=info),
        patch.object(BranchInfoService, "fetch_branch_only", return_value=info),
    ):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            with patch.object(BranchInfoBar, "update_state") as update_mock:
                app._render_branch_state()
                app._render_branch_state()
                assert update_mock.call_count == 0


async def test_render_diff_emits_first_real_view(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """A None → view transition must emit one update_state call."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    with patch.object(BranchInfoService, "fetch_info", side_effect=RuntimeError):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            app._last_branch_info = None
            app._last_view = None
            new_info = _make_branch_info(branch="123-foo", issue_number=123)
            app._last_branch_info = new_info
            with patch.object(BranchInfoBar, "update_state") as update_mock:
                app._render_branch_state()
                assert update_mock.call_count == 1
                emitted = update_mock.call_args[0][0]
                assert isinstance(emitted, BranchInfoView)
                assert emitted.info is new_info


async def test_render_diff_emits_when_returning_to_none(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """A view → None transition must emit update_state(None)."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="main")
    with patch.object(BranchInfoService, "fetch_info", return_value=info):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            assert app._last_view is not None
            app._last_branch_info = None
            with patch.object(BranchInfoBar, "update_state") as update_mock:
                app._render_branch_state()
                assert update_mock.call_count == 1
                assert update_mock.call_args[0][0] is None


async def test_render_diff_emits_when_field_changes(
    make_icoder_app: Callable[..., ICoderApp],
    tmp_path: Path,
) -> None:
    """A field change in the view must emit a fresh update_state call."""
    runtime_info = _make_runtime_info(tmp_path)
    app = make_icoder_app(runtime_info=runtime_info)
    info = _make_branch_info(branch="42-x", issue_number=42, issue_title="t")
    with patch.object(BranchInfoService, "fetch_info", return_value=info):
        async with app.run_test() as pilot:
            await pilot.pause(delay=0.3)
            assert app._last_view is not None
            app._last_pr_number = 99
            with patch.object(BranchInfoBar, "update_state") as update_mock:
                app._render_branch_state()
                assert update_mock.call_count == 1
                emitted = update_mock.call_args[0][0]
                assert isinstance(emitted, BranchInfoView)
                assert emitted.pr_number == 99
