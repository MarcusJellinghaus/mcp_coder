"""Footer segment: the last Launch bot cycle run.

Times are shown in local time.
"""

from __future__ import annotations

from ..cycles.launch_bot import BOT_SUMMARY, CYCLE_NAME, BotSummary
from ..model import Attention, FooterItem, HubSnapshot
from .base import FooterSegment, hhmm


def _plural(n: int) -> str:
    return "" if n == 1 else "s"


def _bot_text(summary: BotSummary, when: str) -> tuple[str, str]:
    """Return the text after ``Bot HH:MM · `` and the tooltip of ``summary``.

    Args:
        summary: The last run's ``BOT_SUMMARY``.
        when: The run's local ``HH:MM``.

    Returns:
        ``(text, tooltip)``.
    """
    if summary.kind == "lock_held":
        pid_part = f" (pid {summary.pid})" if summary.pid is not None else ""
        since_part = f" since {hhmm(summary.since)}" if summary.since is not None else ""
        return (
            f"lock held by {summary.detail}{pid_part}{since_part}",
            f"Skipped: {summary.detail}{pid_part} holds the dispatch lock{since_part}.",
        )
    if summary.kind == "rate_limited":
        return (
            "rate limited",
            "Stopped by the GitHub rate limit; dispatch resumes after the pause.",
        )
    if summary.kind == "no_repos":
        return (
            "no usable repo",
            "No repo with Launch bot on has a usable config — see hub-launch.log.",
        )
    if summary.kind == "failed":
        return f"failed: {summary.detail}", f"Dispatch failed: {summary.detail}"
    n, s = summary.started, _plural(summary.started)
    text = f"{n} build{s} started"
    lines = [
        f"The Launch bot ran its dispatch cycle at {when} and started {n}"
        f" Jenkins workflow build{s}. 0 can also mean the executor job was"
        " busy: the coordinator then skips the repo while work waits."
    ]
    if summary.failed:
        text += ", failed"
        lines.append("Failed: the dispatch stopped after an error — see hub-launch.log.")
    if summary.stopped:
        text += ", stopped"
        lines.append(
            "Stopped: the run was interrupted (Launch bot switched off or hub closing)."
        )
    if summary.skipped_config:
        sc = len(summary.skipped_config)
        text += f" · {sc} repo{_plural(sc)} skipped (config)"
        lines.append(
            "Skipped (config): "
            + "; ".join(f"{r}: {err}" for r, err in summary.skipped_config)
        )
    if summary.waiting_issues:
        text += f" · {len(summary.waiting_issues)} waiting"
        lines.append(
            "Waiting >10m with idle executors: " + ", ".join(summary.waiting_issues)
        )
    return text, "\n".join(lines)


def render_launch_bot(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the last bot cycle run: time and summary, or its error.

    The error branch comes first: when a run raises, the engine keeps the
    previous run's summary, which no longer describes the last run.

    Returns:
        ``Bot HH:MM · <summary>`` with a tooltip explaining it (``ran``
        without a summary), or ``Bot HH:MM · error`` in yellow with the error
        as tooltip; ``None`` until the cycle has run.
    """
    if "bot" in snapshot.launch_repos and not snapshot.launch_repos["bot"]:
        return FooterItem(
            "Bot · no repo enabled",
            "No repo enabled for Launch bot — enable repos in Settings → Repos….",
            Attention.YELLOW,
        )
    state = snapshot.cycles.get(CYCLE_NAME)
    if state is None or state.last_run is None:
        return None
    when = hhmm(state.last_run)
    if state.last_error:
        return FooterItem(f"Bot {when} · error", state.last_error, Attention.YELLOW)
    fact = snapshot.global_facts.get(BOT_SUMMARY)
    if fact is None or fact.value is None:
        return FooterItem(f"Bot {when} · ran")
    text, tooltip = _bot_text(fact.value, when)
    attention = (
        Attention.YELLOW
        if fact.value.lock_warned or fact.value.waiting_issues
        else Attention.NONE
    )
    return FooterItem(f"Bot {when} · {text}", tooltip, attention)


LAUNCH_BOT_SEGMENT = FooterSegment("launch_bot", 40, render_launch_bot, "centre")
