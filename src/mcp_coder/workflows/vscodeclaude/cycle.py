"""VSCodeClaude launch cycle and status data collection.

The cleanup → restart → apply → launch cycle, the issue-cache builder and the
status data gathering. Rate limits are raised as ``GitHubRateLimitError``;
the caller logs the stop line.
"""

import logging
from collections import defaultdict
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any, NamedTuple

from ...mcp_workspace_github import (
    GitHubRateLimitError,
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
)
from ...utils.log_utils import OUTPUT
from ...utils.repo_config import load_repo_config
from ...utils.user_config import get_cache_refresh_minutes
from ...workflow_utils.rate_limit import as_rate_limit, raise_if_rate_limited
from .assessment import apply_assessments, build_assessments, occupied_count
from .cleanup import cleanup_stale_sessions
from .config import repo_full_name_from_url
from .eligible_launch import process_eligible_issues
from .issues import build_eligible_issues_with_branch_check, find_untrusted_launch_keys
from .session_restart import restart_closed_sessions
from .sessions import load_sessions
from .types import (
    LaunchCycleResult,
    LaunchOutcome,
    SessionAction,
    SessionAssessment,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    record_outcome,
)

logger = logging.getLogger(__name__)


def build_cached_issues_by_repo(
    repo_names: list[str],
    sessions: list[VSCodeClaudeSession] | None = None,
    force_refresh: bool = False,
    extra_issues: Mapping[str, Collection[int]] | None = None,
) -> tuple[dict[str, dict[int, IssueData]], set[str]]:
    """Build cached issues dict for all configured repos.

    Args:
        repo_names: List of repository config names
        sessions: Optional list of sessions. If provided, session issue numbers
                  will be included as additional_issues to ensure closed issues
                  from existing sessions are fetched.
        force_refresh: Bypass the cache age check and fetch every repo's
                       issues from GitHub.
        extra_issues: More issue numbers per repo full name to pass as
                      ``additional_issues`` (e.g. closed issues a caller
                      still shows).

    Returns:
        Tuple of (cached_issues_by_repo, failed_repos)
    """
    cached_issues_by_repo: dict[str, dict[int, IssueData]] = {}
    failed_repos: set[str] = set()

    # Build session issue numbers by repo if sessions provided
    sessions_by_repo: dict[str, list[int]] = defaultdict(list)
    if sessions:
        for session in sessions:
            sessions_by_repo[session["repo"]].append(session["issue_number"])
        logger.debug(
            "Building cache with %d session issue numbers across %d repos",
            sum(len(issues) for issues in sessions_by_repo.values()),
            len(sessions_by_repo),
        )
    for extra_repo, numbers in (extra_issues or {}).items():
        sessions_by_repo[extra_repo].extend(numbers)

    for repo_name in repo_names:
        repo_full_name = ""
        try:
            repo_config: dict[str, Any] = load_repo_config(repo_name)
            repo_url_val = repo_config.get("repo_url", "")
            repo_url = repo_url_val if isinstance(repo_url_val, str) else ""
            if not repo_url:
                continue

            repo_full_name = repo_full_name_from_url(repo_url)
            if not repo_full_name:
                continue

            # Session and extra issue numbers for this repo, de-duplicated
            additional_issues: list[int] | None = None
            if repo_full_name in sessions_by_repo:
                additional_issues = list(
                    dict.fromkeys(sessions_by_repo[repo_full_name])
                )
                logger.debug(
                    "Fetching cache for %s with %d additional session issues",
                    repo_full_name,
                    len(additional_issues),
                )

            # Create issue manager and fetch cached issues
            issue_manager_instance: IssueManager = IssueManager(repo_url=repo_url)
            all_issues = get_all_cached_issues(
                RepoIdentifier.from_full_name(repo_full_name),
                issue_manager=issue_manager_instance,
                force_refresh=force_refresh,
                cache_refresh_minutes=get_cache_refresh_minutes(),
                additional_issues=additional_issues,  # ← Include closed session issues
            )

            # Build issues_by_number dict
            issues_by_number: dict[int, IssueData] = {
                issue["number"]: issue for issue in all_issues
            }
            cached_issues_by_repo[repo_full_name] = issues_by_number

        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
            raise_if_rate_limited(e)
            logger.warning(f"Failed to build cache for {repo_name}: {e}")
            if repo_full_name:
                failed_repos.add(repo_full_name)

    return cached_issues_by_repo, failed_repos


def rate_limit_or_raise(exc: Exception) -> GitHubRateLimitError:
    """Return the rate limit behind exc; re-raise exc if it is not one."""
    rate_limit = as_rate_limit(exc)
    if rate_limit is None:
        raise exc
    return rate_limit


def run_launch_cycle(
    repo_names: list[str],
    vscodeclaude_config: VSCodeClaudeConfig,
    *,
    max_sessions: int,
    cleanup: bool,
    repo_filter: str | None,
    skip_github_install: bool,
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
    enabled_repos: list[str] | None = None,
    log_level: int | None = None,
    outcomes: list[LaunchOutcome] | None = None,
    skip_issues: Collection[tuple[str, int]] = frozenset(),
    restart_skip_reasons: dict[str, str] | None = None,
) -> LaunchCycleResult:
    """Run one cleanup → restart → apply → launch cycle.

    On the first GitHub rate limit the converted ``GitHubRateLimitError`` is
    raised, after the disk-only phases ran.

    Args:
        repo_names: Configured repository names.
        vscodeclaude_config: VSCodeClaude config.
        max_sessions: Session capacity.
        cleanup: Delete stale folders (otherwise a dry run lists them).
        repo_filter: Only launch for this repository name, if given.
        skip_github_install: Skip the GitHub install in launched sessions.
        cached_issues_by_repo: Issue cache owned by the caller. When given,
            no cache is built, issues missing from it are not fetched (their
            facts are unknown), a repo missing from it is skipped at DEBUG,
            and an empty cache skips the launch phase. The caller's dict is
            not modified.
        enabled_repos: Config section names allowed to launch. When given,
            the sessions of the other configured repos (and of repos whose
            ``repo_url`` cannot be parsed) are neither cleaned, restarted nor
            launched; they are still assessed, applied and counted against
            ``max_sessions``. ``None`` enables every repo.
        log_level: One level for the decision lines, the summary lines
            ("Restarted", "Started N new session(s)", the capacity lines),
            cleanup's "Skipping" line and the "no linked branch" line.
            ``None`` keeps each line at its default level.
        outcomes: Caller-owned sink, appended in place with one
            :class:`LaunchOutcome` per action of cleanup, restart and launch,
            plus one ``skipped`` outcome per HOLD session of a repo that is
            not excluded. A folder the queued-delete retry deleted gets only
            its ``deleted`` outcome: no HOLD outcome and no restart. Outcomes
            recorded before a rate limit stay in the list when the cycle
            raises. ``None`` records nothing.
        skip_issues: ``(repo full name, issue number)`` pairs, repos compared
            casefolded: their sessions are not restarted and the issues are
            not launched. Assessment, cleanup, apply and the capacity count
            still cover them.
        restart_skip_reasons: Optional caller-owned sink, passed to
            ``restart_closed_sessions`` as ``skip_reasons``: ``folder ->
            reason`` for each RESTART candidate it tried and did not restart.
            ``None`` passes nothing.

    Returns:
        The cycle's data; the summary lines are already logged.
    """
    # Load sessions early so closed session issues are included in the cache
    store = load_sessions()
    sessions_list = store["sessions"]

    launch_names, exclude = _split_enabled(repo_names, enabled_repos)

    supplied = cached_issues_by_repo is not None
    # Keyword arguments only when a cache is supplied, so the CLI call stays
    # build_assessments(sessions, cache).
    assess_kwargs: dict[str, Any] = {"fetch_missing": False} if supplied else {}
    summary_level = OUTPUT if log_level is None else log_level
    # log_level is passed on only when set, so the CLI call shapes stay
    # unchanged.
    level_kwargs: dict[str, Any] = {}
    if log_level is not None:
        assess_kwargs["decision_log_level"] = log_level
        level_kwargs["log_level"] = log_level
    # outcomes likewise, passed on only when set.
    sink_kwargs: dict[str, Any] = {} if outcomes is None else {"outcomes": outcomes}

    # Set on the first GitHub rate limit: later GitHub phases are skipped,
    # disk-only phases (cleanup, apply_assessments) still run.
    rate_limited: GitHubRateLimitError | None = None
    rate_limit_cause: Exception | None = None

    # Build cached issues for all repos (used for staleness checks)
    # Pass sessions so closed session issues are included (mirrors status command)
    # Build the full assessment for every session once at command entry
    # (read-only: snapshot taken once, no disk writes here). Cleanup now
    # consumes the assessments directly; restart still reads the legacy
    # active_set shape, so project the verdicts onto it until it is migrated.
    cache: dict[str, dict[int, IssueData]]
    try:
        if cached_issues_by_repo is not None:
            # Shallow copy: restart replaces top-level entries.
            cache = dict(cached_issues_by_repo)
        else:
            cache, _ = build_cached_issues_by_repo(repo_names, sessions_list)
        assessments = build_assessments(sessions_list, cache, **assess_kwargs)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        rate_limited = rate_limit_or_raise(exc)
        rate_limit_cause = exc
        cache = {}
        # Offline assessments: no cache, so no GitHub calls.
        assessments = build_assessments(sessions_list, None, **assess_kwargs)
    active_set = {
        folder: assessment.verdict.active for folder, assessment in assessments.items()
    }

    # Step 1: Handle cleanup (BEFORE restart)
    # - Always runs: dry_run=True shows what would be cleaned, dry_run=False actually deletes
    # - This ensures users always see what's cleanable
    # exclude_repos only when non-empty, so the CLI call shape is unchanged.
    cleanup_kwargs: dict[str, Any] = {"exclude_repos": exclude} if exclude else {}
    cleanup_kwargs.update(level_kwargs)
    cleanup_kwargs.update(sink_kwargs)
    # Folders the queued-delete retry deleted already have their ``deleted``
    # outcome; HOLD and restart must not record a second one.
    deleted_by_retry: set[str] = set()
    cleanup_result = cleanup_stale_sessions(
        workspace_base=vscodeclaude_config["workspace_base"],
        assessments=assessments,
        dry_run=not cleanup,
        deleted_by_retry=deleted_by_retry,
        **cleanup_kwargs,
    )
    if outcomes is not None:
        _record_hold_outcomes(
            outcomes, sessions_list, assessments, exclude, deleted_by_retry
        )
    # Restart skips folders without an assessment, so filtering the map is
    # enough to keep it off the excluded repos, the retry-deleted folders and
    # the sessions of skipped issues.
    skip = frozenset((repo.casefold(), number) for repo, number in skip_issues)
    restart_assessments = assessments
    if exclude or deleted_by_retry or skip:
        repo_of = {s["folder"]: s["repo"] for s in sessions_list}
        skipped_folders = {
            s["folder"]
            for s in sessions_list
            if (s["repo"].casefold(), s["issue_number"]) in skip
        }
        restart_assessments = {
            folder: assessment
            for folder, assessment in assessments.items()
            if repo_of.get(folder) not in exclude
            and not _in_folders(folder, deleted_by_retry)
            and folder not in skipped_folders
        }

    # Step 2: Restart closed sessions (pass cache for staleness checks).
    # Restart now consumes the prebuilt assessments directly (verdict +
    # decision); the active_set shim survives only for the launch-capacity
    # message and the not-yet-migrated status table (Step 8).
    # Filled as sessions relaunch, so a rate limit partway keeps them.
    restarted: list[VSCodeClaudeSession] = []
    restart_kwargs: dict[str, Any] = dict(sink_kwargs)
    if restart_skip_reasons is not None:
        restart_kwargs["skip_reasons"] = restart_skip_reasons
    if rate_limited is None:
        try:
            restart_closed_sessions(
                assessments=restart_assessments,
                cached_issues_by_repo=cache,
                restarted=restarted,
                **restart_kwargs,
            )
        except Exception as exc:  # pylint: disable=broad-exception-caught
            rate_limited = rate_limit_or_raise(exc)
            rate_limit_cause = exc
    for session in restarted:
        repo_short = session["repo"].split("/")[-1]
        logger.log(
            summary_level,
            "Restarted: %s #%s (%s) PID:%s",
            repo_short,
            session["issue_number"],
            session["status"],
            session["vscode_pid"],
        )

    # Apply the assessment (last_active advance, inactive_since stamps) in one
    # atomic write. This is the single mutation point of the pipeline; status
    # never calls it (it is write-free). ``sessions_list`` is the build-time
    # set (captured before cleanup/restart removed any), so the audit trail
    # still records the destructive deletes that cleanup persisted out of the
    # store. The audit gets a run block only when this run acted or a stamp
    # changed (a dry run deletes nothing). Restarted folders are not stamped:
    # their assessment predates the restart, which cleared the stamp.
    acted = bool(cleanup_result["deleted"]) or bool(deleted_by_retry) or bool(restarted)
    apply_assessments(
        assessments,
        sessions_list,
        write_audit=acted,
        exclude={session["folder"] for session in restarted},
    )

    if rate_limited is not None:
        raise rate_limited from rate_limit_cause

    # current_count tracks occupied+restarted+newly-launched sessions across
    # the per-repo loop. A session holds a slot while active or within launch
    # grace (a just-launched one can assess as inactive). The assessments
    # record restarted sessions as inactive outside grace (their snapshot was
    # taken before restart; a restart needs longer inactivity than the grace),
    # so add len(restarted) without counting any session twice.
    current_count = occupied_count(assessments) + len(restarted)
    active_folders = [folder for folder, alive in active_set.items() if alive]

    # Step 3: Check repo list (already loaded above)
    if not repo_names:
        logger.error("No repositories configured in config file")
        return LaunchCycleResult(
            restarted, [], current_count, max_sessions, active_folders, True
        )

    if supplied and not cache:
        logger.debug("No cached issues supplied, skipping launch")
        return LaunchCycleResult(
            restarted, [], current_count, max_sessions, active_folders, False
        )

    # Step 4: Process each repository
    # Filled as sessions launch, so a rate limit in a later repo keeps them.
    total_started: list[VSCodeClaudeSession] = []
    try:
        _launch_for_repos(
            repo_filter,
            skip_github_install,
            launch_names,
            vscodeclaude_config,
            max_sessions,
            current_count,
            _without_issues(cache, skip) if skip else cache,
            active_set,
            restarted,
            total_started,
            missing_cache_level=logging.DEBUG if supplied else logging.ERROR,
            summary_level=summary_level,
            log_level=log_level,
            outcomes=outcomes,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        rate_limit = rate_limit_or_raise(exc)
        _log_started_sessions(total_started, summary_level)
        raise rate_limit from exc
    return LaunchCycleResult(
        restarted,
        total_started,
        current_count + len(total_started),
        max_sessions,
        active_folders,
        False,
    )


def _repo_full_name(repo_name: str) -> str:
    """Return ``owner/repo`` of a configured repo; "" without a parseable URL."""
    repo_url_val = load_repo_config(repo_name).get("repo_url")
    repo_url = repo_url_val if isinstance(repo_url_val, str) else ""
    if not repo_url:
        return ""
    return repo_full_name_from_url(repo_url)


def _split_enabled(
    repo_names: list[str], enabled_repos: list[str] | None
) -> tuple[list[str], frozenset[str]]:
    """Split the configured repos into launch names and excluded full names.

    Args:
        repo_names: Configured repository names.
        enabled_repos: Config section names allowed to launch; ``None``
            enables every repo.

    Returns:
        The repo names to launch for, and the full names of the configured
        repos that are not enabled. A repo without a parseable ``repo_url``
        is not enabled. Repos missing from the config are never excluded.
    """
    if enabled_repos is None:
        return repo_names, frozenset()
    full = {name: _repo_full_name(name) for name in repo_names}
    launch_names = [n for n in repo_names if n in enabled_repos and full[n]]
    launch_full = {full[n] for n in launch_names}
    exclude = (
        frozenset(f for n, f in full.items() if f and n not in launch_names)
        - launch_full
    )
    return launch_names, exclude


def _without_issues(
    cache: dict[str, dict[int, IssueData]], skip: frozenset[tuple[str, int]]
) -> dict[str, dict[int, IssueData]]:
    """Return a copy of ``cache`` without the issues in ``skip``.

    Args:
        cache: Cached issues keyed by repo full name, then issue number.
        skip: ``(casefolded repo full name, issue number)`` pairs to drop.

    Returns:
        A new dict of new per-repo dicts; ``cache`` is not modified.
    """
    return {
        repo: {
            number: issue
            for number, issue in issues.items()
            if (repo.casefold(), number) not in skip
        }
        for repo, issues in cache.items()
    }


def _in_folders(folder: str, folders: set[str]) -> bool:
    """Tell whether ``folder`` is in ``folders`` (paths compared normalised).

    Args:
        folder: Folder path to look up.
        folders: Folder paths to look in.

    Returns:
        True when ``folder`` is in ``folders`` either as given or as
        normalised by ``str(Path(folder))``, False otherwise.
    """
    return folder in folders or str(Path(folder)) in folders


def _record_hold_outcomes(
    outcomes: list[LaunchOutcome],
    sessions: list[VSCodeClaudeSession],
    assessments: dict[str, SessionAssessment],
    exclude: frozenset[str],
    deleted_by_retry: set[str],
) -> None:
    """Record one ``skipped`` outcome per HOLD session of a non-excluded repo.

    HOLD has no acting phase (cleanup and restart leave it alone), so the
    cycle is its only emitter. A folder the queued-delete retry deleted
    already has its ``deleted`` outcome and gets none here.
    """
    for session in sessions:
        assessment = assessments.get(session["folder"])
        if assessment is None or session["repo"] in exclude:
            continue
        if _in_folders(session["folder"], deleted_by_retry):
            continue
        if assessment.decision.action == SessionAction.HOLD:
            record_outcome(
                outcomes,
                session["repo"],
                session["issue_number"],
                "skipped",
                assessment.decision.reason,
            )


def _log_started_sessions(
    started: list[VSCodeClaudeSession], level: int = OUTPUT
) -> None:
    """Log the "Started N new session(s)" summary; no-op when nothing started."""
    if not started:
        return
    logger.log(level, "Started %d new session(s):", len(started))
    for session in started:
        repo_short = session["repo"].split("/")[-1]
        logger.log(
            level,
            "  %s - #%s: %s",
            repo_short,
            session["issue_number"],
            session["status"],
        )


def _launch_for_repos(
    repo_filter: str | None,
    skip_github_install: bool,
    repo_names: list[str],
    vscodeclaude_config: VSCodeClaudeConfig,
    max_sessions: int,
    current_count: int,
    cached_issues_by_repo: dict[str, dict[int, IssueData]],
    active_set: dict[str, bool],
    restarted: list[VSCodeClaudeSession],
    total_started: list[VSCodeClaudeSession],
    missing_cache_level: int = logging.ERROR,
    summary_level: int = OUTPUT,
    log_level: int | None = None,
    outcomes: list[LaunchOutcome] | None = None,
) -> None:
    """Launch eligible issues per repo, then summarise.

    Args:
        repo_filter: Only launch for this repository name, if given.
        skip_github_install: Skip the GitHub install in launched sessions.
        repo_names: Configured repository names.
        vscodeclaude_config: VSCodeClaude config.
        max_sessions: Session capacity.
        current_count: Active plus restarted sessions before launching.
        cached_issues_by_repo: Cached issues keyed by repo full name.
        active_set: Folder → active flag, for the capacity message.
        restarted: Sessions restarted in this run, for the capacity message.
        total_started: List that launched sessions are appended to per repo,
            so the caller keeps them when a rate limit raises partway through.
        missing_cache_level: Log level of the line for a repo missing from
            the cache.
        summary_level: Log level of the summary lines.
        log_level: Passed to ``process_eligible_issues`` when not ``None``.
        outcomes: Passed to ``process_eligible_issues`` when not ``None``.
    """
    level_kwargs: dict[str, Any] = {} if log_level is None else {"log_level": log_level}
    if outcomes is not None:
        level_kwargs["outcomes"] = outcomes
    for repo_name in repo_names:
        # Apply repo filter if specified
        if repo_filter and repo_name != repo_filter:
            continue

        repo_config = load_repo_config(repo_name)

        # Build validated config dict - use empty string fallback for optional repo_url
        repo_url_val = repo_config.get("repo_url")
        repo_url = repo_url_val if isinstance(repo_url_val, str) else ""
        validated_config: dict[str, str] = {
            "repo_url": repo_url,
        }

        if not repo_url:
            logger.error(
                "No repo_url configured for repo %s — skipping",
                repo_name,
            )
            continue

        repo_full_name = repo_full_name_from_url(repo_url)
        if not repo_full_name or repo_full_name not in cached_issues_by_repo:
            logger.log(
                missing_cache_level,
                "No cached issues available for repo %s (cache build may have failed) — skipping",
                repo_name,
            )
            continue

        all_cached_issues = list(cached_issues_by_repo.get(repo_full_name, {}).values())

        started = process_eligible_issues(
            repo_name=repo_name,
            repo_config=validated_config,
            vscodeclaude_config=vscodeclaude_config,
            max_sessions=max_sessions,
            current_count=current_count,
            all_cached_issues=all_cached_issues,
            skip_github_install=skip_github_install,
            **level_kwargs,
        )
        total_started.extend(started)
        current_count += len(started)

    # Print summary
    if total_started:
        _log_started_sessions(total_started, summary_level)
    elif current_count >= max_sessions:
        active_folders = [Path(f).name for f, alive in active_set.items() if alive]
        restarted_folders = [Path(s["folder"]).name for s in restarted]
        logger.log(
            summary_level,
            "No new sessions started — at capacity (%d/%d). "
            "Counted: active=%s restarted=%s",
            current_count,
            max_sessions,
            active_folders,
            restarted_folders,
        )
    else:
        logger.log(
            summary_level,
            "No new sessions started (active: %d/%d)",
            current_count,
            max_sessions,
        )


class StatusData(NamedTuple):
    """Data the status command renders."""

    assessments: dict[str, SessionAssessment]
    cached_issues_by_repo: dict[str, dict[int, IssueData]]
    eligible_issues: list[tuple[str, IssueData]]
    issues_without_branch: set[tuple[str, int]]
    untrusted_keys: set[tuple[str, int]]


def collect_status(
    repo_names: list[str],
    sessions: list[VSCodeClaudeSession],
    *,
    repo_filter: str | None,
    with_launch_preview: bool = True,
) -> StatusData:
    """Gather the data of the status command (write-free).

    Args:
        repo_names: Configured repository names.
        sessions: Sessions from the store.
        repo_filter: Only look up trust for this repository name, if given.
        with_launch_preview: Also gather the eligible issues, the issues
            without branch and the untrusted launch keys.

    Returns:
        The assessments and the cache; the launch-preview fields are empty
        without ``with_launch_preview``.
    """
    # Build cached issues for staleness checks, including session issues
    # to ensure closed issues from existing sessions are properly detected
    cached_issues_by_repo, _ = build_cached_issues_by_repo(repo_names, sessions)

    # Build the assessment for every session once at command entry. Status is
    # WRITE-FREE: it never calls apply_assessments, so no last_active
    # advance happens here. The display consumes the assessments directly
    # now, so the legacy active_set shim is no longer built here.
    assessments = build_assessments(sessions, cached_issues_by_repo)

    # --explain skips the branch-check network traversal needed only for the
    # status table.
    if not with_launch_preview:
        return StatusData(assessments, cached_issues_by_repo, [], set(), set())

    # Build eligible issues list and issues_without_branch set.
    # Pass the pre-fetched cached_issues_by_repo so
    # build_eligible_issues_with_branch_check does not re-traverse the cache
    # via get_cached_eligible_vscodeclaude_issues() (issue #701 Fix #3).
    eligible_issues, issues_without_branch = build_eligible_issues_with_branch_check(
        repo_names, cached_issues_by_repo=cached_issues_by_repo
    )

    # Trust lookups only for rows the table shows as "Create and start".
    untrusted_keys = find_untrusted_launch_keys(
        eligible_issues, sessions, issues_without_branch, repo_filter
    )
    return StatusData(
        assessments,
        cached_issues_by_repo,
        eligible_issues,
        issues_without_branch,
        untrusted_keys,
    )
