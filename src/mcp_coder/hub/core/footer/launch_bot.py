"""Footer segment: the last Launch bot cycle run.

Times are shown in local time.
"""

from __future__ import annotations

from ..cycles.bot_summary import BOT_SUMMARY, BotSummary
from ..cycles.launch_bot import CYCLE_NAME
from ..model import Attention, FooterItem, HubSnapshot
from .base import NO_REPO_TEXT, FooterSegment, hhmm

NO_REPO_TOOLTIP = (
    "Launch bot is on, but no shown repo is enabled for it: tick repos in"
    " Settings → Repos… (a repo needs executor_job_path in config.toml)."
)


def _plural(n: int) -> str:
    return "" if n == 1 else "s"


def _with_skipped(summary: BotSummary, text: str, tooltip: str) -> tuple[str, str]:
    """Append the repos the run skipped for their config to text and tooltip.

    Returns:
        ``(text, tooltip)``: `` · N repo(s) skipped (config)`` on the text and
        one ``repo: reason`` line per skipped repo on the tooltip.
    """
    if not summary.skipped:
        return text, tooltip
    n = len(summary.skipped)
    lines = [tooltip, *(f"{repo}: {reason}" for repo, reason in summary.skipped)]
    return f"{text} · {n} repo{_plural(n)} skipped (config)", "\n".join(lines)


def _lock_text(summary: BotSummary) -> tuple[str, str]:
    """Return text and tooltip of a ``lock_held`` run; pid and since when known.

    Returns:
        ``(text, tooltip)``.
    """
    holder = summary.detail
    if summary.pid is not None:
        holder += f" (pid {summary.pid})"
    if summary.since is None:
        return (
            f"lock held by {holder}",
            f"Skipped: {holder} holds the dispatch lock.",
        )
    since = hhmm(summary.since)
    return (
        f"lock held by {holder} since {since}",
        f"Skipped: {holder} has held the dispatch lock since {since}.",
    )


def _bot_text(summary: BotSummary, when: str) -> tuple[str, str]:
    """Return the text after ``Bot HH:MM · `` and the tooltip of ``summary``.

    Args:
        summary: The last run's ``BOT_SUMMARY``.
        when: The run's local ``HH:MM``.

    Returns:
        ``(text, tooltip)``, without the skipped repos.
    """
    if summary.kind == "lock_held":
        return _lock_text(summary)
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
        lines.append("Failed: the dispatch stopped after an error — see hub.log.")
    if summary.stopped:
        text += ", stopped"
        lines.append(
            "Stopped: the run was interrupted (Launch bot switched off or hub closing)."
        )
    return text, "\n".join(lines)


def render_launch_bot(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the last bot cycle run: time and summary, or its error.

    An empty bot repo set wins over any run: an older run no longer says why
    nothing is dispatched. The error branch comes next: when a run raises,
    the engine keeps the previous run's summary, which no longer describes
    the last run.

    Returns:
        ``Bot · no repo enabled`` in yellow while Launch bot is on without a
        repo; else ``Bot HH:MM · <summary>`` with a tooltip explaining it
        (``ran`` without a summary; yellow with the summary's warning leading
        the tooltip), or ``Bot HH:MM · error`` in yellow with the error as
        tooltip; ``None`` until the cycle has run.
    """
    if snapshot.launch_repos.get("bot") == ():
        return FooterItem(f"Bot · {NO_REPO_TEXT}", NO_REPO_TOOLTIP, Attention.YELLOW)
    state = snapshot.cycles.get(CYCLE_NAME)
    if state is None or state.last_run is None:
        return None
    when = hhmm(state.last_run)
    if state.last_error:
        return FooterItem(f"Bot {when} · error", state.last_error, Attention.YELLOW)
    fact = snapshot.global_facts.get(BOT_SUMMARY)
    if fact is None or fact.value is None:
        return FooterItem(f"Bot {when} · ran")
    summary = fact.value
    text, tooltip = _with_skipped(summary, *_bot_text(summary, when))
    if summary.warning is None:
        return FooterItem(f"Bot {when} · {text}", tooltip)
    return FooterItem(
        f"Bot {when} · {text}",
        f"{summary.warning}\n\n{tooltip}",
        Attention.YELLOW,
    )


LAUNCH_BOT_SEGMENT = FooterSegment("launch_bot", 40, render_launch_bot, "centre")
