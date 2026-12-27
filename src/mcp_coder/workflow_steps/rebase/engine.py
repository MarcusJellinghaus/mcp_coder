"""Automated ``mcp-coder rebase`` workflow — Python-driven (Issues #1066, #1085).

Python executes every git operation and every check deterministically, in this
order: guards → the rebase itself with its conflict loop → the per-request
check loop (``check_loop.verify_and_fix``) → git corroboration → force-push,
with a ``finally`` abort safety net. The check loop runs the bound requests
one at a time, in binding order, and measures a request's baseline at the
pre-rebase commit only when that request has findings. The LLM is a content
editor only, invoked for exactly two jobs — resolving non-``pr_info/`` merge
conflicts (three-stage content inlined by Python) and fixing the regressions of
one failing request. Success is decided purely from repository state plus a
set-difference of failure keys; the LLM never self-reports an outcome.
"""

import logging
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.mcp_workspace_git import (
    RebaseResult,
    commit_all_changes,
    fetch_remote,
    get_conflict_blob_info,
    get_latest_commit_sha,
    git_push,
    has_staged_changes,
    is_rebase_in_progress,
    needs_rebase,
    rebase_abort,
    rebase_continue,
    rebase_skip,
    rebase_start,
    resolve_take_theirs_or_remove,
    stage_all_changes,
)
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.toolkit_runner import bash_grants_of, get_binding, llm_permissions
from mcp_coder.workflow_steps.commit import run_formatters
from mcp_coder.workflow_steps.constants import WORKFLOW_PUSH_ATTEMPTS
from mcp_coder.workflow_utils.base_branch import check_base_branch_on_origin
from mcp_coder.workflow_utils.failure_handling import format_elapsed_time

from .check_loop import verify_and_fix
from .checks import CheckRunError
from .conflicts import (
    _build_conflict_prompt,
    _has_conflict_markers,
)
from .git_only import (
    CheckProblem,
    LlmRebaseStats,
    RebaseOutcome,
    RebaseReason,
    _check_branch_not_moved,
    _is_clean,
    _reset_hard,
)
from .guards import (
    _check_pr_info_absent_on_base,
    _preflight,
    _resolve_base_branch,
)
from .prompt import (
    _build_regression_fix_prompt,
    _check_tool_texts,
    _marker_filter_text,
)
from .session import _prompt_in_session

logger = logging.getLogger(__name__)

# Suffix of an abort text whose reset to the pre-rebase commit failed; callers
# match it in ``llm_detail`` to tell whether the branch was reset.
RESTORE_FAILED_NOTE = "; restoring pre-rebase state FAILED (see log)"


def _rebase_in_progress_or_none(project_dir: Path) -> bool | None:
    """Best-effort rebase-state probe for except/finally sites.

    Returns:
        Whether a rebase is in progress, or None (logged) if it cannot be
        determined.
    """
    try:
        return is_rebase_in_progress(project_dir)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.error("Could not determine rebase state: %s", exc)
        return None


def _abort_rebase(project_dir: Path) -> None:
    """Best-effort ``git rebase --abort`` (never raises; a failure is logged).

    Used by the ``finally`` safety net.
    """
    result = rebase_abort(project_dir)
    if not result["success"]:
        logger.error(
            "git rebase --abort failed: %s", result["stderr"] or result["error"]
        )


def _restore_note(project_dir: Path, sha: str) -> str:
    """Restore pre-rebase state via the shared ``_reset_hard``.

    Returns:
        The suffix for the user-visible abort message.
    """
    if _reset_hard(project_dir, sha):
        return "; pre-rebase state restored"
    return RESTORE_FAILED_NOTE


def _rebase_success_shape(project_dir: Path, pre_sha: str) -> bool:
    """Return True iff HEAD moved off ``pre_sha``, tree is clean, and not mid-rebase.

    This is the git-side corroboration of a claimed rebase success: no rebase may
    be in progress, the working tree must be clean, and HEAD must differ from the
    pre-rebase commit. An undeterminable rebase state (logged) counts as failure.
    """
    if _rebase_in_progress_or_none(project_dir) is not False:
        return False
    if not _is_clean(project_dir):
        return False
    return get_latest_commit_sha(project_dir) != pre_sha


# --- Conflict handling ---


def _stage_all_and_continue(project_dir: Path) -> RebaseResult:
    """Stage everything and run the non-interactive ``rebase --continue``.

    Staging everything is deliberate (no pathspec): per-file adds break on
    delete/modify resolutions and adjacent LLM edits. A staging failure
    surfaces via the continue (it stops again) and the loop's re-check.

    Returns:
        The ``RebaseResult`` of the continue; ``stopped_on_conflict`` usually
        means the next commit also conflicts (the loop's continue condition).
    """
    stage_all_changes(project_dir)
    return rebase_continue(project_dir)


# --- Per-request check loop: check_loop.py; check runs: checks.py ---


# --- LLM steps ---

_MARKER_RETRY_PROMPT = (
    "Conflict markers remain in: {files}. Edit these files so they contain the "
    "final merged content with no conflict markers. Same tools and rules as before."
)


# --- Orchestrator --------------------------------------------------------------

_MAX_SAME_FILE_CONFLICTS = 3  # /rebase abort rule 4


@dataclass
class _Run:
    """State of one ``run_llm_rebase`` call, shared by its named steps."""

    project_dir: Path
    provider: str
    mcp_config: str | None
    settings_file: str | None
    automated: bool
    # Automated callers print their own stage lines; keep these off OUTPUT there.
    stage_level: int
    base: str = ""
    pre_sha: str = ""
    checks_seconds: float = 0.0
    session_id: str | None = None
    env_vars: dict[str, str] = field(default_factory=dict)
    conflict_counts: Counter[str] = field(default_factory=Counter)
    # Rebase stops whose conflicts went to the LLM (names the session steps).
    stops: int = 0
    # LLM fix turns so far (names the session steps: one number per rebase).
    fix_turns: int = 0
    resolved: set[str] = field(default_factory=set)


def _end(
    run: _Run,
    reason: RebaseReason,
    text: str,
    *,
    needs_human: bool = False,
    push_rejected: bool = False,
    stats: LlmRebaseStats | None = None,
    check_problem: CheckProblem | None = None,
) -> RebaseOutcome:
    """Log the end of the run and build the outcome.

    Automated runs log every failure as ``LLM rebase failed: <text>`` at
    OUTPUT level: the calling workflow owns the verdict, so no ERROR here.
    Interactive runs log a needs-human stop and the force-push rejection as
    ``Aborted: <text>`` at OUTPUT level and any other failure as an error.
    Success logs the text at OUTPUT level in both modes.

    Args:
        run: The run state (``automated`` changes the logging only).
        reason: The outcome reason.
        text: Human-readable end text, stored as ``llm_detail``.
        needs_human: The run stopped where a person must look.
        push_rejected: The force-push was rejected (changes the logging only).
        stats: Facts of the run, set on the force-push success.
        check_problem: Why the checks stopped the run, when they did.

    Returns:
        The ``RebaseOutcome`` for ``reason`` / ``text``.
    """
    if reason != "ok" and run.automated:
        logger.log(OUTPUT, "LLM rebase failed: %s", text)
    elif needs_human or push_rejected:
        logger.log(OUTPUT, "Aborted: %s", text)
    elif reason != "ok":
        logger.error("%s", text)
    else:
        logger.log(OUTPUT, "%s", text)
    return RebaseOutcome(
        reason,
        llm_detail=text,
        needs_human=needs_human,
        llm_stats=stats,
        check_problem=check_problem,
    )


def _prompt(
    run: _Run,
    prompt: str,
    step_name: str,
    bash_grants: Sequence[str] | None = None,
) -> None:
    """Send one prompt in the run's resumable LLM session, keeping its id."""
    _, run.session_id = _prompt_in_session(
        prompt,
        run.session_id,
        project_dir=run.project_dir,
        provider=run.provider,
        env_vars=run.env_vars,
        mcp_config=run.mcp_config,
        settings_file=run.settings_file,
        step_name=step_name,
        bash_grants=bash_grants,
    )


def _guards(run: _Run, base_branch: str | None) -> RebaseOutcome | None:
    """Pre-flight, base-branch and ``pr_info/``-on-base guards; sets ``run.base``.

    Returns:
        The failure outcome of the first guard that fails, else None.
    """
    err = _preflight(run.project_dir)
    if err:
        return _end(run, "rebase_failed", f"Pre-flight failed: {err}")

    base, base_err = _resolve_base_branch(run.project_dir, base_branch)
    if base_err:
        return _end(run, "rebase_failed", f"Base-branch guard failed: {base_err}")
    # Guaranteed by _resolve_base_branch when base_err is falsy.
    assert base is not None  # noqa: S101  # nosec B101
    run.base = base

    fetch_remote(run.project_dir, "origin")

    missing_err = check_base_branch_on_origin(run.project_dir, base)
    if missing_err:
        return _end(run, "rebase_failed", f"Base-branch guard failed: {missing_err}")

    pr_info_err = _check_pr_info_absent_on_base(run.project_dir, base)
    if pr_info_err:
        return _end(run, "rebase_failed", f"pr_info/ guard failed: {pr_info_err}")
    return None


def _check_needed(run: _Run) -> RebaseOutcome | None:
    """Short-circuit when the branch is already current with ``origin/<base>``.

    Returns:
        ``ok`` for a genuine no-op, a failure when the check itself failed,
        else None (a rebase is needed).
    """
    needed, reason = needs_rebase(run.project_dir, run.base)
    if needed:
        return None
    # needs_rebase signals real failures (missing origin/<base>, fetch
    # failure, detached HEAD, ...) via an "error: " reason prefix; those are
    # errors, not a genuine up-to-date no-op.
    if reason.startswith("error:"):
        return _end(
            run,
            "rebase_failed",
            f"Rebase check failed for origin/{run.base}: {reason}",
        )
    return _end(run, "ok", f"Already current with origin/{run.base}; nothing to do")


def _check_start(run: _Run) -> RebaseOutcome | None:
    """Record HEAD as ``run.pre_sha`` and run the first branch-moved check.

    Returns:
        The failure outcome, else None.
    """
    pre_sha = get_latest_commit_sha(run.project_dir)
    if pre_sha is None:
        return _end(run, "rebase_failed", "Could not resolve HEAD commit before rebase")
    run.pre_sha = pre_sha

    # needs_rebase has just fetched, so the tracking ref is current.
    branch_check = _check_branch_not_moved(run.project_dir, pre_sha)
    if branch_check in ("moved", "error"):
        return _end(
            run,
            "branch_moved" if branch_check == "moved" else "push_failed",
            "Branch check failed; nothing rebased or pushed",
        )
    return None


def _rebase(run: _Run) -> RebaseOutcome | None:
    """Start the rebase and resolve every conflict stop until it completes.

    Returns:
        The failure outcome of a stop that cannot be resolved, else None.
    """
    logger.info(
        "Rebasing %s onto origin/%s...",
        get_branch_name_for_logging(run.project_dir),
        run.base,
    )
    loop_started = time.monotonic()
    result: RebaseResult = rebase_start(run.project_dir, f"origin/{run.base}")
    while result["status"] != "completed":
        step = _resolve_stop(run, result)
        if isinstance(step, RebaseOutcome):
            return step
        result = step

    if run.stops:
        logger.log(
            OUTPUT,
            "Conflicts resolved (%s)",
            format_elapsed_time(time.monotonic() - loop_started),
        )
    return None


def _resolve_stop(run: _Run, result: RebaseResult) -> RebaseResult | RebaseOutcome:
    """Handle one rebase stop: skip, auto-resolve ``pr_info/``, LLM for the rest.

    Returns:
        The ``RebaseResult`` of the skip / continue, or the failure outcome.
    """
    project_dir = run.project_dir
    if result["status"] == "error":
        detail = (result["stderr"] or "").strip() or result["error"]
        return _end(
            run,
            "rebase_failed",
            f"git rebase failed unexpectedly: {detail}",
            needs_human=True,
        )
    info = get_conflict_blob_info(project_dir)
    if not info["success"]:
        return _end(
            run,
            "rebase_failed",
            f"could not read conflicts: {info['error']}",
            needs_human=True,
        )
    files = [entry["path"] for entry in info["entries"]]
    if not files:
        if not has_staged_changes(project_dir):
            # Resolved commit became empty (all changes already on base).
            logger.info("Skipping commit made redundant by rebase (already on base)...")
            return rebase_skip(project_dir)
        return _end(
            run,
            "rebase_failed",
            "rebase stopped without conflicted files: "
            f"{(result['stderr'] or '').strip()}",
            needs_human=True,
        )
    binary = next(
        (entry["path"] for entry in info["entries"] if entry["is_binary"]), None
    )
    if binary:
        return _end(
            run, "rebase_failed", f"binary conflict in {binary}", needs_human=True
        )
    run.conflict_counts.update(files)
    repeated = [
        f
        for f, count in run.conflict_counts.items()
        if count >= _MAX_SAME_FILE_CONFLICTS
    ]
    if repeated:
        return _end(
            run,
            "rebase_failed",
            f"{repeated[0]} conflicted at "
            f"{run.conflict_counts[repeated[0]]} rebase stops",
            needs_human=True,
        )
    pr_info_files = [f for f in files if f.startswith("pr_info/")]
    for file in pr_info_files:
        # Keep the feature side; removed if the feature branch deleted it.
        if not resolve_take_theirs_or_remove(project_dir, file)["success"]:
            return _end(
                run, "rebase_failed", f"could not auto-resolve {file}", needs_human=True
            )
    others = [f for f in files if f not in pr_info_files]
    if others:
        logger.log(
            OUTPUT,
            "Resolving %d conflicted file(s) via LLM: %s",
            len(others),
            ", ".join(others),
        )
        run.stops += 1
        stopped = _resolve_with_llm(run, others)
        if stopped is not None:
            return stopped
        run.resolved.update(others)
    return _stage_all_and_continue(project_dir)


def _resolve_with_llm(run: _Run, files: list[str]) -> RebaseOutcome | None:
    """Let the LLM resolve ``files``, with one marker retry in the same session.

    Returns:
        The failure outcome when conflict markers remain, else None.
    """
    project_dir = run.project_dir
    _prompt(run, _build_conflict_prompt(project_dir, files), f"conflict_{run.stops}")
    unresolved = [f for f in files if _has_conflict_markers(project_dir, f)]
    if unresolved:
        # One retry per stop, resuming the same session.
        _prompt(
            run,
            _MARKER_RETRY_PROMPT.format(files=", ".join(unresolved)),
            f"conflict_{run.stops}_retry",
        )
        unresolved = [f for f in unresolved if _has_conflict_markers(project_dir, f)]
    if unresolved:
        return _end(
            run,
            "rebase_failed",
            f"conflict markers remain in {', '.join(unresolved)}",
            needs_human=True,
        )
    return None


def _entry(run: _Run) -> str:
    """Return the run's binding entry: ``rebase_automated`` or ``rebase``."""
    return "rebase_automated" if run.automated else "rebase"


def _verify(run: _Run) -> tuple[int, RebaseOutcome | None]:
    """Run the per-request check loop on the rebased branch.

    The request list is read once, after the rebase. An empty binding ends
    the loop at once.

    Returns:
        The number of distinct regression keys seen, and the failure outcome
        when the loop stopped (pre-rebase state restored), else None.

    Raises:
        CheckRunError: If the toolkit config fails to load, or a verification
            run fails to run.
    """
    logger.log(run.stage_level, "Verifying no regression...")
    try:
        requests = get_binding(run.project_dir, _entry(run))
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise CheckRunError(f"toolkit: {exc}") from exc
    result = verify_and_fix(
        run.project_dir,
        run.pre_sha,
        requests,
        lambda request, text, fix_text: _fix_turn(run, request, text, fix_text),
        run.stage_level,
    )
    run.checks_seconds += result.checks_seconds
    if result.stop is None:
        return result.regressions_found, None
    note = _restore_note(run.project_dir, run.pre_sha)
    return result.regressions_found, _end(
        run,
        "rebase_failed",
        f"{result.stop}{note}",
        needs_human=True,
        check_problem=result.check_problem,
    )


def _fix_turn(run: _Run, request: str, regression_text: str, fix_text: str) -> None:
    """One LLM fix turn for the regressions of ``request``, then format and commit.

    The prompt's check tools, shell ban and test filter come from the failing
    request's permissions; the session's Bash grants come from the whole
    binding entry.
    """
    perms = llm_permissions(run.project_dir, run.provider, requests=[request])
    check_tools, shell_ban = _check_tool_texts(perms)
    prompt = _build_regression_fix_prompt(
        {
            "check_tools": check_tools,
            "test_filter": _marker_filter_text(run.project_dir, request, perms),
            "regression_output": regression_text,
            "fix_text": fix_text,
            "shell_ban": shell_ban,
        }
    )
    run.fix_turns += 1
    grants = bash_grants_of(llm_permissions(run.project_dir, run.provider, _entry(run)))
    _prompt(run, prompt, f"fix_{run.fix_turns}", grants)
    run_formatters(run.project_dir)
    # Result ignored: nothing to commit is harmless (re-check runs anyway;
    # identical regressions then hit the stall guard or attempt cap).
    commit_all_changes(
        f"fix: resolve regressions from rebase onto origin/{run.base}",
        run.project_dir,
    )


def _finish(run: _Run, regressions_found: int) -> RebaseOutcome:
    """Corroborate the rebase, re-check the branch and force-push with lease.

    Every failure restores the pre-rebase state: never leave a rebased,
    unpushed branch behind.

    Returns:
        ``ok`` with ``llm_stats`` on a push success, else the failure outcome.
    """
    project_dir = run.project_dir
    if not _rebase_success_shape(project_dir, run.pre_sha):
        # Reset is safe here: the rebase completed, so the finally net
        # won't act — same never-leave-rebased-unpushed invariant as the
        # other post-rebase failure paths.
        note = _restore_note(project_dir, run.pre_sha)
        return _end(
            run,
            "rebase_failed",
            f"git state does not corroborate a successful rebase{note}",
            needs_human=True,
        )

    # A fetch during the checks or LLM steps could have outdated the first check.
    branch_check = _check_branch_not_moved(project_dir, run.pre_sha)
    if branch_check in ("moved", "error"):
        note = _restore_note(project_dir, run.pre_sha)
        return _end(
            run,
            "branch_moved" if branch_check == "moved" else "push_failed",
            f"Branch check failed; nothing pushed{note}",
        )

    logger.info("Force-pushing (with lease)...")
    push_result = git_push(
        project_dir, force_with_lease=True, attempts=WORKFLOW_PUSH_ATTEMPTS
    )
    if push_result["success"]:
        branch = get_branch_name_for_logging(project_dir)
        return _end(
            run,
            "ok",
            f"Force-pushed {branch} (with lease)",
            stats=LlmRebaseStats(
                len(run.resolved), regressions_found, run.checks_seconds
            ),
        )

    logger.error("Force-push rejected/failed: %s", push_result.get("error"))
    note = _restore_note(project_dir, run.pre_sha)  # never leave unpushed commits
    return _end(run, "push_failed", f"force-push rejected{note}", push_rejected=True)


def run_llm_rebase(
    project_dir: Path,
    provider: str,
    base_branch: str | None = None,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    automated: bool = False,
) -> RebaseOutcome:
    """Orchestrate the automated rebase (Python-driven).

    Composes the deterministic shell: pre-flight guards -> base-branch guard ->
    ``pr_info/``-on-base guard -> no-op short-circuit -> branch-moved check ->
    Python-executed rebase with a conflict loop (LLM edits content only) ->
    per-request check loop with an on-demand baseline and bounded LLM fix
    turns -> git corroboration gate -> second branch-moved check (with
    restore) -> Python-owned force-push (with restore on rejection) ->
    ``finally`` abort safety net.

    The check loop runs the bound requests one at a time, in binding order.
    A request with findings gets its baseline, measured at the pre-rebase
    commit; after every fix turn the loop starts again at the first request.

    The exit-code mapping of ``mcp-coder rebase`` lives in
    ``cli/commands/rebase.py``.

    ``automated`` runs the checks through the ``rebase_automated`` binding
    instead of ``rebase``. The regression-fix prompt gets the toolkit's
    unattended test-filter instruction when the failing request is
    ``test@unattended``.

    Returns:
        A ``RebaseOutcome`` with the end text as ``llm_detail``: ``"ok"``
        (success or no-op; the push success carries ``llm_stats``),
        ``"rebase_failed"`` (``needs_human`` set where a person must look),
        ``"push_failed"`` (force-push rejected, or the branch check could
        not run) or ``"branch_moved"`` (``origin/<branch>`` has commits this
        checkout does not have).
    """
    run = _Run(
        project_dir=project_dir,
        provider=provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        automated=automated,
        stage_level=logging.INFO if automated else OUTPUT,
    )
    logger.log(run.stage_level, "Starting automated rebase...")

    # Guards run outside the try: the except/finally net must not cover them.
    stopped = _guards(run, base_branch)
    if stopped is None:
        stopped = _check_needed(run)
    if stopped is None:
        stopped = _check_start(run)
    if stopped is not None:
        return stopped

    try:
        run.env_vars = prepare_llm_environment(project_dir)
        stopped = _rebase(run)
        if stopped is not None:
            return stopped
        regressions_found, stopped = _verify(run)
        if stopped is not None:
            return stopped
        return _finish(run, regressions_found)
    except CheckRunError as exc:
        # Verification/re-check infrastructure failure: the rebase already
        # completed, so the finally net cannot restore — explicit reset.
        note = _restore_note(project_dir, run.pre_sha)
        logger.error("Verification checks failed to run: %s", exc)
        return _end(
            run,
            "rebase_failed",
            f"Verification checks failed to run: {exc}{note}",
            needs_human=True,
            check_problem="could_not_run",
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        # LLM failure/timeout or unexpected error. Mid-rebase: the finally net
        # aborts. Post-rebase (regression-fix phase): explicit reset — same
        # never-leave-rebased-unpushed invariant as the paths above. Unknown
        # rebase state: neither (logged by the probe).
        logger.error("Rebase failed: %s", exc)
        detail = str(exc) or type(exc).__name__
        if _rebase_in_progress_or_none(project_dir) is False:
            return _end(
                run,
                "rebase_failed",
                f"{detail}{_restore_note(project_dir, run.pre_sha)}",
                needs_human=True,
            )
        return _end(run, "rebase_failed", detail, needs_human=True)
    finally:
        if _rebase_in_progress_or_none(project_dir):
            _abort_rebase(project_dir)
