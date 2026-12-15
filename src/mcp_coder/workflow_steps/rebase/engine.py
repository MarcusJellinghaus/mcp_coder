"""Automated ``mcp-coder rebase`` workflow — Python-driven (Issues #1066, #1085).

Python executes every git operation and every check deterministically: guards,
the rebase itself, the conflict loop, the baseline-vs-verification regression
comparison, the force-push, and a ``finally`` abort safety net. The LLM is a
content editor only, invoked for exactly two jobs — resolving non-``pr_info/``
merge conflicts (three-stage content inlined by Python) and fixing regressions
found by the deterministic check comparison. Success is decided purely from
repository state plus a set-difference of failure keys; the LLM never
self-reports an outcome.
"""

import functools
import logging
import time
from collections import Counter
from pathlib import Path

from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.mcp_workspace_git import (
    RebaseResult,
    commit_all_changes,
    fetch_remote,
    get_conflict_blob_info,
    get_latest_commit_sha,
    get_working_tree_status,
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
from mcp_coder.utils.toolkit_runner import bash_grants_of, llm_permissions
from mcp_coder.workflow_steps.commit import run_formatters
from mcp_coder.workflow_utils.base_branch import check_base_branch_on_origin
from mcp_coder.workflow_utils.failure_handling import format_elapsed_time

from .checks import (
    CheckRunError,
    FailureKey,
    FixTexts,
    _format_failure_keys,
    _run_all_checks,
)
from .conflicts import (
    _build_conflict_prompt,
    _has_conflict_markers,
)
from .git_only import (
    LlmRebaseStats,
    RebaseOutcome,
    RebaseReason,
    _check_branch_not_moved,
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


def _is_clean(project_dir: Path) -> bool:
    """Fail-closed clean check: a git failure is never clean.

    Returns:
        True only if the status query succeeded and the tree is clean.
    """
    status = get_working_tree_status(project_dir)
    return status["success"] and status["clean"]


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
    return "; restoring pre-rebase state FAILED (see log)"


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


# --- Check baseline / comparison: extracted to checks.py ---


# --- LLM steps ---

_MARKER_RETRY_PROMPT = (
    "Conflict markers remain in: {files}. Edit these files so they contain the "
    "final merged content with no conflict markers. Same tools and rules as before."
)


# --- Orchestrator --------------------------------------------------------------

_MAX_SAME_FILE_CONFLICTS = 3  # /rebase abort rule 4
_MAX_FIX_ATTEMPTS = 2  # /rebase abort rule 5


def _end(
    reason: RebaseReason,
    text: str,
    *,
    automated: bool = False,
    needs_human: bool = False,
    push_rejected: bool = False,
    stats: LlmRebaseStats | None = None,
) -> RebaseOutcome:
    """Log the end of the run and build the outcome.

    Automated runs log every failure as ``LLM rebase failed: <text>`` at
    OUTPUT level: the calling workflow owns the verdict, so no ERROR here.
    Interactive runs log a needs-human stop and the force-push rejection as
    ``Aborted: <text>`` at OUTPUT level and any other failure as an error.
    Success logs the text at OUTPUT level in both modes.

    Args:
        reason: The outcome reason.
        text: Human-readable end text, stored as ``llm_detail``.
        automated: Whether the run is unattended (changes the logging only).
        needs_human: The run stopped where a person must look.
        push_rejected: The force-push was rejected (changes the logging only).
        stats: Facts of the run, set on the force-push success.

    Returns:
        The ``RebaseOutcome`` for ``reason`` / ``text``.
    """
    if reason != "ok" and automated:
        logger.log(OUTPUT, "LLM rebase failed: %s", text)
    elif needs_human or push_rejected:
        logger.log(OUTPUT, "Aborted: %s", text)
    elif reason != "ok":
        logger.error("%s", text)
    else:
        logger.log(OUTPUT, "%s", text)
    return RebaseOutcome(
        reason, llm_detail=text, needs_human=needs_human, llm_stats=stats
    )


def run_llm_rebase(  # noqa: C901  # complexity baseline, #1890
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
    baseline checks -> Python-executed rebase with a conflict loop (LLM edits
    content only) -> regression verification and bounded LLM fix loop -> git
    corroboration gate -> second branch-moved check (with restore) ->
    Python-owned force-push (with restore on rejection) -> ``finally`` abort
    safety net.

    The exit-code mapping of ``mcp-coder rebase`` lives in
    ``cli/commands/rebase.py``.

    ``automated`` runs every check through the ``rebase_automated`` binding
    instead of ``rebase`` and adds the toolkit's unattended test-filter
    instruction to the regression-fix prompt.

    Returns:
        A ``RebaseOutcome`` with the end text as ``llm_detail``: ``"ok"``
        (success or no-op; the push success carries ``llm_stats``),
        ``"rebase_failed"`` (``needs_human`` set where a person must look),
        ``"push_failed"`` (force-push rejected, or the branch check could
        not run) or ``"branch_moved"`` (``origin/<branch>`` has commits this
        checkout does not have).
    """
    end = functools.partial(_end, automated=automated)
    # Automated callers print their own stage lines; keep these off OUTPUT there.
    stage_level = logging.INFO if automated else OUTPUT
    logger.log(stage_level, "Starting automated rebase...")

    checks_seconds = 0.0

    def run_checks() -> tuple[set[FailureKey], FixTexts]:
        """Run every check via ``_run_all_checks``, adding its wall time.

        Returns:
            The failure keys and fix texts of ``_run_all_checks``.
        """
        nonlocal checks_seconds
        started = time.monotonic()
        try:
            return _run_all_checks(project_dir, automated)
        finally:
            checks_seconds += time.monotonic() - started

    err = _preflight(project_dir)
    if err:
        return end("rebase_failed", f"Pre-flight failed: {err}")

    base, base_err = _resolve_base_branch(project_dir, base_branch)
    if base_err:
        return end("rebase_failed", f"Base-branch guard failed: {base_err}")
    # Guaranteed by _resolve_base_branch when base_err is falsy.
    assert base is not None  # noqa: S101  # nosec B101

    fetch_remote(project_dir, "origin")

    missing_err = check_base_branch_on_origin(project_dir, base)
    if missing_err:
        return end("rebase_failed", f"Base-branch guard failed: {missing_err}")

    pr_info_err = _check_pr_info_absent_on_base(project_dir, base)
    if pr_info_err:
        return end("rebase_failed", f"pr_info/ guard failed: {pr_info_err}")

    needed, reason = needs_rebase(project_dir, base)
    if not needed:
        # needs_rebase signals real failures (missing origin/<base>, fetch
        # failure, detached HEAD, ...) via an "error: " reason prefix; those are
        # errors, not a genuine up-to-date no-op.
        if reason.startswith("error:"):
            return end(
                "rebase_failed", f"Rebase check failed for origin/{base}: {reason}"
            )
        return end("ok", f"Already current with origin/{base}; nothing to do")

    pre_sha = get_latest_commit_sha(project_dir)
    if pre_sha is None:
        return end("rebase_failed", "Could not resolve HEAD commit before rebase")

    # needs_rebase has just fetched, so the tracking ref is current.
    branch_check = _check_branch_not_moved(project_dir, pre_sha)
    if branch_check in ("moved", "error"):
        return end(
            "branch_moved" if branch_check == "moved" else "push_failed",
            "Branch check failed; nothing rebased or pushed",
        )

    logger.log(stage_level, "Running baseline checks...")
    try:
        baseline, _ = run_checks()
    except CheckRunError as exc:
        # No git mutation has happened yet — plain infrastructure error.
        return end("rebase_failed", f"Baseline checks failed to run: {exc}")
    if baseline:
        logger.log(
            OUTPUT,
            "%d pre-existing failure(s) in baseline — these will not block the rebase",
            len(baseline),
        )

    try:
        session_id: str | None = None
        env_vars = prepare_llm_environment(project_dir)
        conflict_counts: Counter[str] = Counter()
        stop = 0
        resolved: set[str] = set()

        logger.info(
            "Rebasing %s onto origin/%s...",
            get_branch_name_for_logging(project_dir),
            base,
        )
        loop_started = time.monotonic()
        result: RebaseResult = rebase_start(project_dir, f"origin/{base}")
        while result["status"] != "completed":
            if result["status"] == "error":
                detail = (result["stderr"] or "").strip() or result["error"]
                return end(
                    "rebase_failed",
                    f"git rebase failed unexpectedly: {detail}",
                    needs_human=True,
                )
            info = get_conflict_blob_info(project_dir)
            if not info["success"]:
                return end(
                    "rebase_failed",
                    f"could not read conflicts: {info['error']}",
                    needs_human=True,
                )
            files = [entry["path"] for entry in info["entries"]]
            if not files:
                if not has_staged_changes(project_dir):
                    # Resolved commit became empty (all changes already on base).
                    logger.info(
                        "Skipping commit made redundant by rebase (already on base)..."
                    )
                    result = rebase_skip(project_dir)
                    continue
                return end(
                    "rebase_failed",
                    "rebase stopped without conflicted files: "
                    f"{(result['stderr'] or '').strip()}",
                    needs_human=True,
                )
            binary = next(
                (entry["path"] for entry in info["entries"] if entry["is_binary"]),
                None,
            )
            if binary:
                return end(
                    "rebase_failed", f"binary conflict in {binary}", needs_human=True
                )
            conflict_counts.update(files)
            repeated = [
                f
                for f, count in conflict_counts.items()
                if count >= _MAX_SAME_FILE_CONFLICTS
            ]
            if repeated:
                return end(
                    "rebase_failed",
                    f"{repeated[0]} conflicted at "
                    f"{conflict_counts[repeated[0]]} rebase stops",
                    needs_human=True,
                )
            pr_info_files = [f for f in files if f.startswith("pr_info/")]
            for file in pr_info_files:
                # Keep the feature side; removed if the feature branch deleted it.
                if not resolve_take_theirs_or_remove(project_dir, file)["success"]:
                    return end(
                        "rebase_failed",
                        f"could not auto-resolve {file}",
                        needs_human=True,
                    )
            others = [f for f in files if f not in pr_info_files]
            if others:
                logger.log(
                    OUTPUT,
                    "Resolving %d conflicted file(s) via LLM: %s",
                    len(others),
                    ", ".join(others),
                )
                stop += 1
                _, session_id = _prompt_in_session(
                    _build_conflict_prompt(project_dir, others),
                    session_id,
                    project_dir=project_dir,
                    provider=provider,
                    env_vars=env_vars,
                    mcp_config=mcp_config,
                    settings_file=settings_file,
                    step_name=f"conflict_{stop}",
                )
                unresolved = [
                    f for f in others if _has_conflict_markers(project_dir, f)
                ]
                if unresolved:
                    # One retry per stop, resuming the same session.
                    _, session_id = _prompt_in_session(
                        _MARKER_RETRY_PROMPT.format(files=", ".join(unresolved)),
                        session_id,
                        project_dir=project_dir,
                        provider=provider,
                        env_vars=env_vars,
                        mcp_config=mcp_config,
                        settings_file=settings_file,
                        step_name=f"conflict_{stop}_retry",
                    )
                    unresolved = [
                        f for f in unresolved if _has_conflict_markers(project_dir, f)
                    ]
                if unresolved:
                    return end(
                        "rebase_failed",
                        f"conflict markers remain in {', '.join(unresolved)}",
                        needs_human=True,
                    )
                resolved.update(others)
            result = _stage_all_and_continue(project_dir)

        if stop:
            logger.log(
                OUTPUT,
                "Conflicts resolved (%s)",
                format_elapsed_time(time.monotonic() - loop_started),
            )

        logger.log(stage_level, "Verifying no regression...")
        keys, fix_texts = run_checks()
        regressions = keys - baseline
        # Push is reached only with no regression left, so all were fixed.
        regressions_found = len(regressions)
        attempt = 0
        last_text: str | None = None
        # Loaded on the first fix turn only, so a clean rebase logs no
        # dropped-grants warning.
        perms: list[str] | None = None
        while regressions and attempt < _MAX_FIX_ATTEMPTS:
            text = _format_failure_keys(regressions)
            if text == last_text:
                break  # stall guard: the LLM changed nothing observable
            last_text = text
            attempt += 1
            if perms is None:
                entry = "rebase_automated" if automated else "rebase"
                perms = llm_permissions(project_dir, provider, entry)
            check_tools, shell_ban = _check_tool_texts(perms)
            logger.log(
                OUTPUT,
                "Fixing %d regression(s) (attempt %d/%d)...",
                len(regressions),
                attempt,
                _MAX_FIX_ATTEMPTS,
            )
            actions = sorted({key.split(": ", 1)[0] for key in regressions})
            prompt = _build_regression_fix_prompt(
                {
                    "check_tools": check_tools,
                    "test_filter": _marker_filter_text(project_dir, automated, perms),
                    "regression_output": text,
                    "fix_text": "\n\n".join(
                        fix_texts[a] for a in actions if fix_texts.get(a)
                    ),
                    "shell_ban": shell_ban,
                }
            )
            _, session_id = _prompt_in_session(
                prompt,
                session_id,
                project_dir=project_dir,
                provider=provider,
                env_vars=env_vars,
                mcp_config=mcp_config,
                settings_file=settings_file,
                step_name=f"fix_{attempt}",
                bash_grants=bash_grants_of(perms),
            )
            run_formatters(project_dir)
            # Result ignored: nothing to commit is harmless (re-check runs anyway;
            # identical regressions then hit the stall guard or attempt cap).
            commit_all_changes(
                f"fix: resolve regressions from rebase onto origin/{base}", project_dir
            )
            keys, fix_texts = run_checks()
            regressions = keys - baseline
        if regressions:
            note = _restore_note(project_dir, pre_sha)
            return end(
                "rebase_failed",
                f"{len(regressions)} unfixed regression(s){note}",
                needs_human=True,
            )

        if not _rebase_success_shape(project_dir, pre_sha):
            # Reset is safe here: the rebase completed, so the finally net
            # won't act — same never-leave-rebased-unpushed invariant as the
            # other post-rebase failure paths.
            note = _restore_note(project_dir, pre_sha)
            return end(
                "rebase_failed",
                f"git state does not corroborate a successful rebase{note}",
                needs_human=True,
            )

        # A fetch during the checks or LLM steps could have outdated the first check.
        branch_check = _check_branch_not_moved(project_dir, pre_sha)
        if branch_check in ("moved", "error"):
            note = _restore_note(project_dir, pre_sha)
            return end(
                "branch_moved" if branch_check == "moved" else "push_failed",
                f"Branch check failed; nothing pushed{note}",
            )

        logger.info("Force-pushing (with lease)...")
        push_result = git_push(project_dir, force_with_lease=True)
        if push_result["success"]:
            branch = get_branch_name_for_logging(project_dir)
            return end(
                "ok",
                f"Force-pushed {branch} (with lease)",
                stats=LlmRebaseStats(len(resolved), regressions_found, checks_seconds),
            )

        logger.error("Force-push rejected/failed: %s", push_result.get("error"))
        note = _restore_note(project_dir, pre_sha)  # never leave unpushed commits
        return end("push_failed", f"force-push rejected{note}", push_rejected=True)
    except CheckRunError as exc:
        # Verification/re-check infrastructure failure: the rebase already
        # completed, so the finally net cannot restore — explicit reset.
        note = _restore_note(project_dir, pre_sha)
        logger.error("Verification checks failed to run: %s", exc)
        return end(
            "rebase_failed",
            f"Verification checks failed to run: {exc}{note}",
            needs_human=True,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        # LLM failure/timeout or unexpected error. Mid-rebase: the finally net
        # aborts. Post-rebase (regression-fix phase): explicit reset — same
        # never-leave-rebased-unpushed invariant as the paths above. Unknown
        # rebase state: neither (logged by the probe).
        logger.error("Rebase failed: %s", exc)
        detail = str(exc) or type(exc).__name__
        if _rebase_in_progress_or_none(project_dir) is False:
            return end(
                "rebase_failed",
                f"{detail}{_restore_note(project_dir, pre_sha)}",
                needs_human=True,
            )
        return end("rebase_failed", detail, needs_human=True)
    finally:
        if _rebase_in_progress_or_none(project_dir):
            _abort_rebase(project_dir)
