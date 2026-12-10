"""Tests for hub.core.footer.launch_bot: the last bot cycle segment."""

from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta

import pytest

from mcp_coder.hub.core.cycles.launch_bot import BOT_SUMMARY, CYCLE_NAME, BotSummary
from mcp_coder.hub.core.footer.launch_bot import (
    LAUNCH_BOT_SEGMENT,
    render_launch_bot,
)
from mcp_coder.hub.core.model import (
    Attention,
    CycleState,
    Fact,
    FooterItem,
    HubSnapshot,
)
from tests.hub.conftest import NOW, make_snapshot

LAST_RUN = NOW - timedelta(minutes=2)
TWO_STARTED = BotSummary("dispatched", started=2)


def _hhmm(when: datetime) -> str:
    return f"{when.astimezone():%H:%M}"


def _snapshot(
    state: CycleState | None, summary: BotSummary | None = None
) -> HubSnapshot:
    cycles = {} if state is None else {CYCLE_NAME: state}
    facts = {} if summary is None else {BOT_SUMMARY: Fact(summary, None)}
    return make_snapshot(cycles=cycles, global_facts=facts)


def _render(summary: BotSummary) -> FooterItem | None:
    return render_launch_bot(_snapshot(CycleState(last_run=LAST_RUN), summary))


def _dispatched_tooltip(n: str) -> str:
    return (
        f"The Launch bot ran its dispatch cycle at {_hhmm(LAST_RUN)} and started"
        f" {n}. 0 can also mean the executor job was busy: the coordinator then"
        " skips the repo while work waits."
    )


FAILED_LINE = "Failed: the dispatch stopped after an error — see hub.log."
STOPPED_LINE = (
    "Stopped: the run was interrupted (Launch bot switched off or hub closing)."
)


def test_segment_id_and_order() -> None:
    assert LAUNCH_BOT_SEGMENT.id == "launch_bot"
    assert LAUNCH_BOT_SEGMENT.order == 40
    assert LAUNCH_BOT_SEGMENT.zone == "centre"
    assert LAUNCH_BOT_SEGMENT.render is render_launch_bot


def test_no_cycle_state_is_hidden() -> None:
    assert render_launch_bot(_snapshot(None, TWO_STARTED)) is None


def test_never_ran_is_hidden() -> None:
    assert render_launch_bot(_snapshot(CycleState(), TWO_STARTED)) is None


@pytest.mark.parametrize(
    ("summary", "text", "tooltip"),
    [
        (
            BotSummary("dispatched", started=2),
            "2 builds started",
            _dispatched_tooltip("2 Jenkins workflow builds"),
        ),
        (
            BotSummary("dispatched", started=0),
            "0 builds started",
            _dispatched_tooltip("0 Jenkins workflow builds"),
        ),
        (
            BotSummary("dispatched", started=1),
            "1 build started",
            _dispatched_tooltip("1 Jenkins workflow build"),
        ),
        (
            BotSummary("dispatched", started=1, failed=True, stopped=True),
            "1 build started, failed, stopped",
            "\n".join(
                [
                    _dispatched_tooltip("1 Jenkins workflow build"),
                    FAILED_LINE,
                    STOPPED_LINE,
                ]
            ),
        ),
        (
            BotSummary("dispatched", started=0, stopped=True),
            "0 builds started, stopped",
            "\n".join([_dispatched_tooltip("0 Jenkins workflow builds"), STOPPED_LINE]),
        ),
        (
            BotSummary("lock_held", detail="coordinator"),
            "lock held by coordinator",
            "Skipped: coordinator holds the dispatch lock.",
        ),
        (
            BotSummary("rate_limited"),
            "rate limited",
            "Stopped by the GitHub rate limit; dispatch resumes after the pause.",
        ),
        (
            BotSummary("no_repos"),
            "no usable repo",
            "No repo with Launch bot on has a usable config — see hub.log.",
        ),
        (
            BotSummary("failed", detail="jenkins down"),
            "failed: jenkins down",
            "Dispatch failed: jenkins down",
        ),
    ],
    ids=[
        "dispatched",
        "zero-started",
        "one-started",
        "failed-stopped",
        "stopped",
        "lock-held",
        "rate-limited",
        "no-repos",
        "failed",
    ],
)
def test_summary_text_and_tooltip(summary: BotSummary, text: str, tooltip: str) -> None:
    assert _render(summary) == FooterItem(f"Bot {_hhmm(LAST_RUN)} · {text}", tooltip)


def test_missing_summary_says_ran() -> None:
    item = render_launch_bot(_snapshot(CycleState(last_run=LAST_RUN)))
    assert item == FooterItem(f"Bot {_hhmm(LAST_RUN)} · ran")


NO_REPO = FooterItem(
    "Bot · no repo enabled",
    "Launch bot is on, but no shown repo is enabled for it: tick repos in"
    " Settings → Repos… (a repo needs executor_job_path in config.toml).",
    Attention.YELLOW,
)


def test_empty_bot_set_says_no_repo_enabled() -> None:
    assert render_launch_bot(make_snapshot(launch_repos={"bot": ()})) == NO_REPO


def test_empty_bot_set_wins_over_an_older_run() -> None:
    snapshot = dataclasses.replace(
        _snapshot(CycleState(last_run=LAST_RUN, last_error="boom"), TWO_STARTED),
        launch_repos={"bot": ()},
    )
    assert render_launch_bot(snapshot) == NO_REPO


def test_missing_bot_key_keeps_the_run_summary() -> None:
    snapshot = dataclasses.replace(
        _snapshot(CycleState(last_run=LAST_RUN), TWO_STARTED),
        launch_repos={"interactive": ()},
    )
    item = render_launch_bot(snapshot)
    assert item is not None
    assert item.text == f"Bot {_hhmm(LAST_RUN)} · 2 builds started"
    assert render_launch_bot(make_snapshot(launch_repos={"bot": ("a",)})) is None


def test_last_error_wins_over_summary() -> None:
    state = CycleState(last_run=LAST_RUN, last_error="RuntimeError: boom")
    item = render_launch_bot(_snapshot(state, TWO_STARTED))
    assert item == FooterItem(
        f"Bot {_hhmm(LAST_RUN)} · error", "RuntimeError: boom", Attention.YELLOW
    )
