"""One coordinator dispatch cycle.

Collects the eligible issues of the configured repositories, sorts them by
stage and config order, and dispatches them through the Jenkins executor jobs.
"""

import copy
import logging
import threading
from time import sleep  # module-level name so tests patch cycle.sleep only
from typing import Literal, NamedTuple

from mcp_coder.config.label_config import load_label_catalogue, status_labels
from mcp_coder.config.workflow_mapping import (
    ISSUE_ANALYSIS_DISPATCH_LABELS,
    WORKFLOW_MAPPING,
    first_workflow_label,
)

from ...jenkins_operations.client import JenkinsClient
from ...jenkins_operations.executor import find_waiting_build
from ...jenkins_operations.models import BuildInfo
from ...mcp_workspace_github import (
    BodyTrust,
    BodyTrustResult,
    IssueBranchManager,
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
    update_issue_labels_in_cache,
)
from ...utils.log_utils import OUTPUT
from ...utils.repo_config import load_repo_config, validate_repo_config
from ...utils.user_config import get_cache_refresh_minutes
from ...workflow_utils.issue_trust import evaluate_body_trust
from ...workflow_utils.rate_limit import raise_if_rate_limited
from ..pr_health import PR_CREATED_LABEL, check_pr_health
from .core import (
    DispatchResult,
    _drop_running_issues,
    _filter_eligible_issues,
    dispatch_workflow,
    get_eligible_issues,
    stage_index,
)
from .dispatch_lock import LockHolder, dispatch_lock, dispatch_lock_path
from .park import ParkCandidate, issues_to_park, park_issues
from .repo_alerts import log_repo_alerts

logger = logging.getLogger(__name__)


class _Repo(NamedTuple):
    """Per-repository values the dispatch loop needs."""

    # Position in config order, the sort tie-break. Not named ``index``:
    # that would shadow tuple.index.
    config_index: int
    name: str
    repo_identifier: RepoIdentifier
    config: dict[str, str]
    issue_manager: IssueManager
    branch_manager: IssueBranchManager
    # Blocked-state key, as Jenkins reports it: two spellings of one path share it.
    job_url: str
    # First configured path that resolved to job_url; used for capacity checks.
    job_path: str


def _dispatch_sort_key(item: tuple[IssueData, _Repo]) -> tuple[int, int]:
    """Stage first, then config repo order; extend the tuple for further criteria.

    Returns:
        The sort key of one work item.
    """
    return (stage_index(item[0]), item[1].config_index)


_SKIPPED_TEMPLATES: tuple[tuple[BodyTrust, str], ...] = (
    (
        BodyTrust.UNTRUSTED,
        "Skipped %d issue(s) in %s with untrusted body (review the body, then edit"
        " it as the token user, allowlist the author or remove the label): %s",
    ),
    (
        BodyTrust.LOOKUP_FAILED,
        "Skipped %d issue(s) in %s: body trust lookup failed (check the token and"
        " GitHub, or edit the body as the token user): %s",
    ),
)


def _log_skipped_issues(
    skipped: dict[str, list[tuple[int, BodyTrustResult]]],
) -> None:
    """Log one WARNING per repo and non-trusted body status.

    Each skipped issue needs an operator: the coordinator never dispatches it
    until its body is trusted, so the warning repeats on every run.

    Args:
        skipped: Skipped issue numbers and their trust results, keyed by repo name.
    """
    for repo_name, repo_skipped in skipped.items():
        for status, template in _SKIPPED_TEMPLATES:
            hits = [(n, t) for n, t in repo_skipped if t.status is status]
            if hits:
                logger.warning(
                    template,
                    len(hits),
                    repo_name,
                    ", ".join(f"#{number} ({trust.reason})" for number, trust in hits),
                )


def _log_multiple_status_labels(repo_name: str, issues: list[IssueData]) -> None:
    """Log one ERROR per open issue that carries more than one status-* label.

    Closed issues are skipped: the cached list still holds them.

    Args:
        repo_name: Repository name used in the message.
        issues: Cached issues of the repository.
    """
    for issue in issues:
        if issue.get("state") != "open":
            continue
        statuses = status_labels(issue["labels"])
        if len(statuses) > 1:
            logger.error(
                "%s #%d has multiple status labels: %s",
                repo_name,
                issue["number"],
                ", ".join(statuses),
            )


def _drop_issue_conversation(
    repo_name: str, issues: list[IssueData], enabled: bool
) -> list[IssueData]:
    """Drop the issues at an analyse-issue label unless ``enabled``.

    Anyone with triage rights can set an analyse-issue label (``status-11`` /
    ``status-11a``) by hand, so the coordinator checks the repo's
    ``issue_conversation`` flag itself. Held issues are logged in one WARNING
    per call, naming the labels they are at, with the recovery command; the
    warning repeats on every run until the label is changed.

    Args:
        repo_name: Repository name used in the message.
        issues: Eligible issues of the repository.
        enabled: The repo's ``issue_conversation`` flag.

    Returns:
        ``issues`` itself when ``enabled``; else a new list of the other
        issues in input order. The issue dicts are never copied or mutated.
    """
    if enabled:
        return issues
    held_issues = [
        issue
        for issue in issues
        if any(label in ISSUE_ANALYSIS_DISPATCH_LABELS for label in issue["labels"])
    ]
    if held_issues:
        held_labels = {
            label
            for issue in held_issues
            for label in issue["labels"]
            if label in ISSUE_ANALYSIS_DISPATCH_LABELS
        }
        logger.warning(
            "Skipped %d issue(s) in %s at %s: issue_conversation is off for this"
            " repo. Enable it, or move them on, run in that repo's checkout: %s",
            len(held_issues),
            repo_name,
            " / ".join(sorted(held_labels)),
            "; ".join(
                f"#{issue['number']}: `mcp-coder gh-tool set-status status-01:created"
                f" --issue {issue['number']}`"
                for issue in held_issues
            ),
        )
    return [
        issue
        for issue in issues
        if not any(label in ISSUE_ANALYSIS_DISPATCH_LABELS for label in issue["labels"])
    ]


def _apply_escalations(
    issues: list[IssueData], escalated: dict[int, str]
) -> list[IssueData]:
    """Return the issues with each PR-health escalation applied as a label swap.

    Mirrors update_issue_labels_in_cache(old=status-10, new=target): escalated
    issues are shallow copies with a new labels list; other labels are kept.
    The input dicts and their labels lists are never mutated: they are shared
    with the issue cache.

    Args:
        issues: Cached issues of the repository.
        escalated: Issue number -> target label, as returned by check_pr_health.

    Returns:
        The issues in the same order; only escalated entries are new dicts.
    """
    result: list[IssueData] = []
    for issue in issues:
        target = escalated.get(issue["number"])
        if target is None:
            result.append(issue)
            continue
        swapped = copy.copy(issue)
        labels = [label for label in issue["labels"] if label != PR_CREATED_LABEL]
        swapped["labels"] = labels if target in labels else [*labels, target]
        result.append(swapped)
    return result


class DispatchRecord(NamedTuple):
    """One dispatch_workflow return or one parked issue, for the hub's log line."""

    kind: Literal["dispatch", "park"]
    repo: str  # repository full name, owner/repo
    issue: int  # issue number
    result: DispatchResult | None  # None for kind "park"


def _collect_work(
    repo_names: list[str],
    force_refresh: bool,
    jenkins_client: JenkinsClient,
    blocked: set[str],
    records: list[DispatchRecord] | None = None,
    *,
    check_repo_alerts: bool = False,
) -> list[tuple[IssueData, _Repo]]:
    """Load each repo's config and fetch its eligible issues, in config order.

    Resolves each repo's executor job and checks its capacity once per job URL,
    before any GitHub call. A busy job's URL is added to ``blocked`` and its
    repos are skipped: no managers, no fetch, no parking (``force_refresh``
    does not override).

    For each repo with capacity and a working issue cache, the multi-status-label
    check, the park selection and PR-health run on the full cached issue list
    (not only the eligible issues). Issues escalated by PR-health are re-filtered
    with their new label (status-10 swapped for the target, as in the issue
    cache), so ``status-71`` / ``status-81`` escalations are dispatched in the
    same run. After PR-health, the repo's security alerts are logged when they
    changed (only with ``check_repo_alerts``). A cache failure falls back to a
    direct fetch of the eligible issues, which also collects the park
    candidates; the label check, PR-health and the alerts check are skipped
    there. A repo without ``issue_conversation`` gets its analyse-issue issues
    dropped from every source (see ``_drop_issue_conversation``).
    An issue whose current step has a running build in the repo's executor job is
    dropped too, using the builds fetched by the capacity check (see
    ``_drop_running_issues``).

    Park candidates (blocked issues at a promotion target) are moved to their
    blocked target label before the repo's work is added; one ``"park"`` record
    per parked issue is appended to ``records``.

    An invalid repo config (ValueError) and a rate limit during a fetch, the
    park write or PR-health propagate to the caller's handlers.

    Args:
        repo_names: Repository names from the config, in config order.
        force_refresh: Bypass the issue cache.
        jenkins_client: Client for the job lookups and capacity checks.
        blocked: Job URLs without capacity; busy jobs found here are added.
        records: Caller-owned sink for the park records, or None.
        check_repo_alerts: Log changed repo security alerts (CLI coordinator
            only; the hub reads them through its own source).

    Returns:
        One (issue, repo) item per eligible issue, unsorted: repos in config
        order, issues in fetch order within a repo.

    Raises:
        JenkinsError: If a job lookup or capacity check fails.
    """  # noqa: DOC502 - raised by get_job_url / find_waiting_build
    work: list[tuple[IssueData, _Repo]] = []
    job_urls: dict[str, str] = {}  # configured path -> job URL
    job_paths: dict[str, str] = {}  # job URL -> first configured path
    running: dict[str, list[BuildInfo]] = {}  # job URL -> running builds
    labels = load_label_catalogue()
    for index, repo_name in enumerate(repo_names):
        # Load and validate repo config
        repo_config = load_repo_config(repo_name)
        validate_repo_config(repo_name, repo_config)

        # Log repository header with URL
        repo_url = repo_config["repo_url"]
        logger.info(f"Processing repository: {repo_url}")

        # Type narrowing: validate_repo_config raises if any fields are None
        # Assert to help mypy understand the values are str after validation
        assert isinstance(repo_config["repo_url"], str)  # noqa: S101
        assert isinstance(repo_config["executor_job_path"], str)  # noqa: S101
        assert isinstance(repo_config["github_credentials_id"], str)  # noqa: S101
        executor_os_val = repo_config.get("executor_os")
        validated_config: dict[str, str] = {
            "repo_url": repo_config["repo_url"],
            "executor_job_path": repo_config["executor_job_path"],
            "github_credentials_id": repo_config["github_credentials_id"],
            "executor_os": (
                executor_os_val if isinstance(executor_os_val, str) else "linux"
            ),
        }

        # Capacity gate, before any GitHub call
        job_path = validated_config["executor_job_path"]
        if job_path not in job_urls:
            job_urls[job_path] = jenkins_client.get_job_url(job_path)
        job_url = job_urls[job_path]
        job_paths.setdefault(job_url, job_path)
        if job_url not in running:
            running[job_url] = []
            if find_waiting_build(jenkins_client, job_paths[job_url], running[job_url]):
                blocked.add(job_url)
        if job_url in blocked:
            logger.debug("Skipping repository %s: executor job busy", repo_name)
            continue

        # Create managers
        issue_manager = IssueManager(repo_url=validated_config["repo_url"])
        branch_manager = IssueBranchManager(repo_url=validated_config["repo_url"])

        # Get all issues using cache, eligible issues filtered from that list
        repo_identifier = RepoIdentifier.from_repo_url(validated_config["repo_url"])
        to_park: list[ParkCandidate] = []
        try:
            all_issues = get_all_cached_issues(
                repo_identifier,
                issue_manager=issue_manager,
                force_refresh=force_refresh,
                cache_refresh_minutes=get_cache_refresh_minutes(),
            )
            eligible_issues = _filter_eligible_issues(all_issues)
        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
            raise_if_rate_limited(e)
            logger.warning(
                f"Cache failed for {repo_identifier.full_name}: {e}, using direct fetch"
            )
            eligible_issues = get_eligible_issues(issue_manager, parked=to_park)
        else:
            # Only with a working cache; errors here must not trigger the fallback.
            # Label check first, so a rate limit in PR-health cannot swallow it.
            _log_multiple_status_labels(repo_name, all_issues)
            to_park = issues_to_park(all_issues, labels)
            if escalated := check_pr_health(repo_name, validated_config, all_issues):
                eligible_issues = _filter_eligible_issues(
                    _apply_escalations(all_issues, escalated)
                )
            # After PR-health, so an alerts rate limit never loses an escalation.
            log_repo_alerts(
                repo_identifier,
                issue_manager,
                force=force_refresh,
                enabled=check_repo_alerts,
            )

        # After every source of eligible issues (cache, PR-health, direct fetch).
        eligible_issues = _drop_issue_conversation(
            repo_name, eligible_issues, repo_config.get("issue_conversation") is True
        )
        eligible_issues = _drop_running_issues(
            repo_name, eligible_issues, running[job_url]
        )

        for number in park_issues(
            repo_name, repo_identifier, issue_manager, to_park, labels
        ):
            if records is not None:
                records.append(
                    DispatchRecord("park", repo_identifier.full_name, number, None)
                )

        logger.info(f"Found {len(eligible_issues)} eligible issues")

        if not eligible_issues:
            logger.info(f"No eligible issues for {repo_name}")
            continue

        repo = _Repo(
            config_index=index,
            name=repo_name,
            repo_identifier=repo_identifier,
            config=validated_config,
            issue_manager=issue_manager,
            branch_manager=branch_manager,
            job_url=job_url,
            job_path=job_paths[job_url],
        )
        work.extend((issue, repo) for issue in eligible_issues)
    return work


def _wait(delay: int, stop: threading.Event | None) -> bool:
    """Wait ``delay`` seconds, or until ``stop`` is set.

    Without a stop event this goes through the module-level ``sleep`` (with one
    argument), the patch point of the tests.

    Args:
        delay: Seconds to wait.
        stop: Event that ends the wait early, or None.

    Returns:
        True if ``stop`` is set.
    """
    if stop is None:
        sleep(delay)
        return False
    return stop.wait(delay)


def _recheck_after_delay(
    jenkins_client: JenkinsClient,
    pending: _Repo,
    delay: int,
    blocked: set[str],
    stop: threading.Event | None = None,
) -> None:
    """Wait ``delay`` seconds, then re-check the job that got the last build.

    Adds ``pending.job_url`` to ``blocked`` when that job still has a waiting
    build. The delay must exceed the Jenkins quiet period: a build in its quiet
    period is a queue item, not a build, and so invisible to the check.
    Returns without the check when ``stop`` is set during the wait.

    Args:
        jenkins_client: Client for the capacity check.
        pending: Repo whose executor job got the last started build.
        delay: Seconds to wait before the check.
        blocked: Job URLs without capacity; updated in place.
        stop: Event that ends the wait and skips the check, or None.

    Raises:
        JenkinsError: If the build list cannot be read.
    """  # noqa: DOC502 - raised by find_waiting_build
    if _wait(delay, stop):
        return
    if find_waiting_build(jenkins_client, pending.job_path):
        blocked.add(pending.job_url)


class DispatchCycleResult(NamedTuple):
    """Outcome of one dispatch cycle."""

    started: int  # workflows started
    failed: bool  # fail-fast stop: label not updated, or a dispatch raised
    stopped: bool = False  # cycle ended early by the stop event
    lock_skipped: bool = False  # another driver held the dispatch lock
    holder: LockHolder | None = None  # that holder; None = unknown or not skipped


def _describe_holder(holder: LockHolder | None) -> str:
    """Format the lock holder for the skip line.

    Returns:
        ``"<owner> (pid <pid>, since <started>)"``, or ``"unknown"``.
    """
    if holder is None:
        return "unknown"
    return f"{holder.owner} (pid {holder.pid}, since {holder.started})"


def _stop_requested(stop: threading.Event | None) -> bool:
    """Tell whether ``stop`` is given and set.

    Returns:
        True if the cycle must end now.
    """
    return stop is not None and stop.is_set()


def run_dispatch_cycle(
    repo_names: list[str],
    jenkins_client: JenkinsClient,
    *,
    force_refresh: bool,
    log_level: str,
    delay: int,
    stop: threading.Event | None = None,
    records: list[DispatchRecord] | None = None,
    owner: str = "coordinator",
    check_repo_alerts: bool = False,
) -> DispatchCycleResult:
    """Collect the eligible issues of repo_names, then dispatch them in stage order.

    The whole cycle runs under the dispatch lock, including the hold of
    ``delay`` after the last started build, so two drivers never dispatch at
    the same time. The dispatch lock is the outermost lock of a cycle. When
    another driver holds it, the cycle logs one skip line (holder and lock
    path) and returns ``lock_skipped=True`` without any Jenkins or GitHub call.

    repo_names order is the sort tie-break. Rate limits propagate from anywhere;
    JenkinsError / ValueError propagate from collection, the re-check and the
    trust gate. Raised inside a dispatch they end the cycle with failed=True.
    The lock is released when an exception propagates.

    ``stop`` is checked before each work item and after each wait; collection
    and a dispatch in progress are not interrupted.

    Args:
        repo_names: Repository names from the config, in config order.
        jenkins_client: Client for the capacity checks and the job starts.
        force_refresh: Bypass the issue cache.
        log_level: Log level passed to the dispatched workflows.
        delay: Seconds to wait after a started build before the next attempt,
            and after the last one before the lock is released.
        stop: Event that ends the cycle early, or None.
        records: Caller-owned sink; one DispatchRecord is appended per parked
            issue (kind "park", result None, during collection) and per
            dispatch_workflow return (kind "dispatch", in dispatch order).
        owner: Name written to the lock holder line, e.g. ``"hub"``.
        check_repo_alerts: Log each repo's security alerts when they changed
            since the last run. Only the CLI coordinator sets it.

    Returns:
        The number of started workflows, whether the cycle stopped fail-fast,
        whether it ended early by ``stop``, and whether it was skipped because
        another driver held the lock (with that holder, if known).

    Raises:
        DispatchLockError: If the lock file cannot be opened or written.
    """  # noqa: DOC502 - raised by dispatch_lock
    path = dispatch_lock_path()
    with dispatch_lock(path, owner) as lock:
        if not lock.acquired:
            logger.log(
                OUTPUT,
                "dispatch lock held by %s, cycle skipped (lock file: %s)",
                _describe_holder(lock.holder),
                path,
            )
            return DispatchCycleResult(
                started=0, failed=False, lock_skipped=True, holder=lock.holder
            )
        logger.info("Dispatch lock acquired: %s", path)
        return _run_cycle(
            repo_names,
            jenkins_client,
            force_refresh=force_refresh,
            log_level=log_level,
            delay=delay,
            stop=stop,
            records=records,
            check_repo_alerts=check_repo_alerts,
        )


def _dispatch_one(
    issue: IssueData,
    repo: _Repo,
    current_label: str,
    jenkins_client: JenkinsClient,
    log_level: str,
    records: list[DispatchRecord] | None,
) -> DispatchResult | None:
    """Dispatch one issue, record it and update the label cache.

    A rate limit in the dispatch or the cache update propagates.

    Returns:
        The DispatchResult, or None when the dispatch raised (logged).
    """
    workflow_config = WORKFLOW_MAPPING[current_label]
    try:
        result = dispatch_workflow(
            issue=issue,
            workflow_name=workflow_config["workflow"],
            repo_config=repo.config,
            repo_name=repo.name,
            jenkins_client=jenkins_client,
            issue_manager=repo.issue_manager,
            branch_manager=repo.branch_manager,
            log_level=log_level,
        )
        if records is not None:
            records.append(
                DispatchRecord(
                    "dispatch", repo.repo_identifier.full_name, issue["number"], result
                )
            )
        if result is DispatchResult.STARTED_LABEL_NOT_UPDATED:
            # Job started, label update failed: no cache update
            return result

        # Update cache with new labels immediately after the dispatch
        try:
            update_issue_labels_in_cache(
                repo.repo_identifier,
                issue_number=issue["number"],
                old_label=current_label,
                new_label=workflow_config["next_label"],
            )
        except Exception as cache_error:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
            raise_if_rate_limited(cache_error)
            logger.warning(
                f"Cache update failed for issue #{issue['number']}: {cache_error}"
            )
        return result
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
        raise_if_rate_limited(e)
        logger.error(f"Failed processing issue #{issue['number']}: {e}")
        return None


def _run_cycle(
    repo_names: list[str],
    jenkins_client: JenkinsClient,
    *,
    force_refresh: bool,
    log_level: str,
    delay: int,
    stop: threading.Event | None = None,
    records: list[DispatchRecord] | None = None,
    check_repo_alerts: bool = False,
) -> DispatchCycleResult:
    """Run one dispatch cycle under the held dispatch lock.

    See ``run_dispatch_cycle`` for the parameters and the error behaviour.

    Returns:
        The cycle outcome; ``lock_skipped`` is always False.
    """
    # Step 4: Collect the eligible issues of all repos, then sort globally
    # (stable: keeps fetch order on ties)
    # Busy executor jobs end up in ``blocked`` (job URLs); ``pending`` is the
    # repo whose job got the last build and still needs its re-check.
    blocked: set[str] = set()
    work = _collect_work(
        repo_names,
        force_refresh,
        jenkins_client,
        blocked,
        records,
        check_repo_alerts=check_repo_alerts,
    )
    work.sort(key=_dispatch_sort_key)

    # Step 5: Dispatch workflows for each eligible issue (fail-fast)
    skipped: dict[str, list[tuple[int, BodyTrustResult]]] = {}
    pending: _Repo | None = None
    started = 0
    failed = False
    stopped = False
    try:
        for issue, repo in work:
            if _stop_requested(stop):
                stopped = True
                break
            if repo.job_url in blocked:
                continue

            current_label = first_workflow_label(issue["labels"])
            if current_label is None:
                logger.error(
                    f"Issue #{issue['number']} has no workflow label, skipping"
                )
                continue

            # The delay is taken before the next attempt; after the last start
            # the tail below holds it, so the next cycle (same or other driver)
            # sees the build after the Jenkins quiet period. Outside the
            # dispatch try: a gate error is not an issue failure.
            if pending is not None:
                _recheck_after_delay(jenkins_client, pending, delay, blocked, stop)
                pending = None
                if _stop_requested(stop):
                    stopped = True
                    break
                if repo.job_url in blocked:
                    continue

            # Gate: never feed an untrusted body to a workflow.
            # Outside the dispatch try so a rate limit stops the run.
            trust = evaluate_body_trust(repo.issue_manager, issue)
            if trust.status is not BodyTrust.TRUSTED:
                logger.debug(
                    "Issue #%d skipped: body %s (%s)",
                    issue["number"],
                    trust.status.value,
                    trust.reason,
                )
                skipped.setdefault(repo.name, []).append((issue["number"], trust))
                continue

            result = _dispatch_one(
                issue, repo, current_label, jenkins_client, log_level, records
            )
            if result is None or result is DispatchResult.STARTED_LABEL_NOT_UPDATED:
                # Fail-fast: a raised dispatch or a failed label update.
                # A job may have started, so the delay is held below.
                failed = True
                pending = repo
                break
            if result is DispatchResult.STARTED:
                pending = repo
                started += 1
    finally:
        _log_skipped_issues(skipped)

    # Hold the delay after the last start; returns at once when stop is set.
    if pending is not None:
        _wait(delay, stop)
    return DispatchCycleResult(started=started, failed=failed, stopped=stopped)
