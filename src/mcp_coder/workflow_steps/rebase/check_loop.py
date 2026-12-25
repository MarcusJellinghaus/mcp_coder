"""Per-request check loop of the LLM rebase, with an on-demand baseline.

After the rebase, the bound requests run one at a time, in binding order
(``check`` before ``test``). A request without findings passes on to the next
one. A request with findings gets its baseline: the branch is reset to
``pre_sha``, the same request runs there, and the branch is reset forward to
the rebased commit. Each request's baseline runs at most once and is kept for
the rest of the loop. Findings that are also in the baseline are pre-existing
and do not block. Any regression left gets one LLM fix turn (through the
``fix_turn`` callback), after which the loop starts again at the first
request.

Attempts and the stall guard are per request: a request gets
``_MAX_FIX_ATTEMPTS`` fix turns, and the same regression text twice in a row
for one request stops the loop.

The loop never restores the branch itself; it returns a plain stop text and
the caller adds the restore. Stop texts:

- ``"N unfixed regression(s)"`` (N counts the failing request only)
- ``"could not read HEAD before the <request> baseline"``
- ``"working tree not clean before the <request> baseline"``
- ``"could not reset to the pre-rebase commit for the <request> baseline"``
- ``"Baseline checks failed to run: <error>"`` (the branch stays at ``pre_sha``)
- ``"could not return to the rebased commit after the <request> baseline"``

A ``CheckRunError`` of a verification run propagates to the caller.
"""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from mcp_coder.mcp_workspace_git import get_latest_commit_sha
from mcp_coder.utils.log_utils import OUTPUT

from .checks import CheckRunError, FailureKey, _format_failure_keys, _run_check
from .git_only import CheckProblem, _is_clean, _reset_hard

logger = logging.getLogger(__name__)

_MAX_FIX_ATTEMPTS = 2  # /rebase abort rule 5, per request

FixTurn = Callable[[str, str, str], None]
"""(request, regression text, fix text): one LLM fix turn plus format and commit."""

_Check = Callable[[str], tuple[set[FailureKey], str]]


@dataclass(frozen=True)
class LoopResult:
    """Outcome of ``verify_and_fix``.

    Attributes:
        stop: The stop text; None when every request ended clean.
        regressions_found: Distinct regression keys seen across all requests.
        checks_seconds: Wall time of every check run, baselines included.
        check_problem: ``"could_not_run"`` when a baseline run failed to run,
            ``"still_failing"`` on unfixed regressions; None for a clean run
            and the other stops (git problems).
    """

    stop: str | None
    regressions_found: int
    checks_seconds: float
    check_problem: CheckProblem | None = None


@dataclass
class _RequestState:
    """Fix-loop state of one request."""

    attempts: int = 0
    last_text: str | None = None
    # Kept once measured: each baseline runs at most once.
    baseline: set[FailureKey] | None = None


def verify_and_fix(
    project_dir: Path,
    pre_sha: str,
    requests: Sequence[str],
    fix_turn: FixTurn,
    stage_level: int,
) -> LoopResult:
    """Run the requests in order and fix their regressions, one request at a time.

    A ``CheckRunError`` of a verification run propagates; one of a baseline
    run becomes a stop text.

    Args:
        project_dir: Path to the project directory.
        pre_sha: HEAD before the rebase, where baselines run.
        requests: The bound ``action@depth`` requests, in binding order.
        fix_turn: Called with ``(request, regression text, fix text)`` for one
            LLM fix turn; the fix text is the verification run's.
        stage_level: Log level of the "Running baseline checks" line.

    Returns:
        The ``LoopResult``: ``stop`` is None when every request is clean.
    """
    seconds = 0.0

    def check(request: str) -> tuple[set[FailureKey], str]:
        nonlocal seconds
        started = time.monotonic()
        try:
            return _run_check(project_dir, request)
        finally:
            seconds += time.monotonic() - started

    states = {request: _RequestState() for request in requests}
    seen: set[FailureKey] = set()
    i = 0
    while i < len(requests):
        request = requests[i]
        state = states[request]
        keys, fix_text = check(request)
        if keys and state.baseline is None:
            try:
                baseline = _baseline(project_dir, pre_sha, request, stage_level, check)
            except CheckRunError as exc:
                return LoopResult(
                    f"Baseline checks failed to run: {exc}",
                    len(seen),
                    seconds,
                    "could_not_run",
                )
            if isinstance(baseline, str):
                return LoopResult(baseline, len(seen), seconds)
            state.baseline = baseline
        regressions = keys - (state.baseline or set())
        if not regressions:
            state.last_text = None  # attempts are kept
            i += 1
            continue
        seen |= regressions
        text = _format_failure_keys(regressions)
        if state.attempts >= _MAX_FIX_ATTEMPTS or text == state.last_text:
            return LoopResult(
                f"{len(regressions)} unfixed regression(s)",
                len(seen),
                seconds,
                "still_failing",
            )
        state.last_text = text
        state.attempts += 1
        logger.log(
            OUTPUT,
            "Fixing %d regression(s) in %s (attempt %d/%d)...",
            len(regressions),
            request,
            state.attempts,
            _MAX_FIX_ATTEMPTS,
        )
        fix_turn(request, text, fix_text)
        i = 0
    return LoopResult(None, len(seen), seconds)


def _baseline(
    project_dir: Path,
    pre_sha: str,
    request: str,
    stage_level: int,
    check: _Check,
) -> set[FailureKey] | str:
    """Run ``request`` at ``pre_sha`` and return to the rebased commit.

    An exception of the baseline run, ``CheckRunError`` included, propagates
    with the branch at ``pre_sha``.

    Args:
        project_dir: Path to the project directory.
        pre_sha: HEAD before the rebase.
        request: The ``action@depth`` request to measure.
        stage_level: Log level of the "Running baseline checks" line.
        check: Runs one request and returns its keys and fix text.

    Returns:
        The baseline failure keys of ``request``, or a stop text.
    """
    head = get_latest_commit_sha(project_dir)
    if head is None:
        return f"could not read HEAD before the {request} baseline"
    if not _is_clean(project_dir):
        return f"working tree not clean before the {request} baseline"
    if not _reset_hard(project_dir, pre_sha):
        return f"could not reset to the pre-rebase commit for the {request} baseline"
    logger.log(stage_level, "Running baseline checks for %s...", request)
    keys, _ = check(request)
    if not _reset_hard(project_dir, head):
        return f"could not return to the rebased commit after the {request} baseline"
    if keys:
        logger.log(
            OUTPUT,
            "%d pre-existing failure(s) in the %s baseline "
            "— these will not block the rebase",
            len(keys),
            request,
        )
    return keys
