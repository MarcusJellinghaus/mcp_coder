"""PR-health escalation for status-10 issues.

Selects the issues, runs the read-only ``assess_pr`` on each and turns the
first hit (merge conflict, CI, code-scanning alerts, review comments) into a
label change.
"""

import logging

from ...config.label_config import (
    build_label_lookups,
    get_ignore_label_names,
    get_labels_config_path,
    load_labels_config,
)
from ...mcp_workspace_github import (
    BranchLookupCache,
    CIResultsManager,
    IssueBranchManager,
    IssueData,
    IssueManager,
    PullRequestCache,
    PullRequestManager,
    RepoIdentifier,
    get_trusted_commenters,
    update_issue_labels_in_cache,
)
from ...utils.log_utils import OUTPUT
from ...workflow_utils.issue_helpers import ignore_reason
from ...workflow_utils.label_transitions import update_workflow_label
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .assess import PrHealth, assess_pr, escalation_target

logger = logging.getLogger(__name__)

PR_CREATED_LABEL = "status-10:pr-created"


def _escalate(
    issue: IssueData,
    issue_manager: IssueManager,
    to_label_id: str,
    to_label_name: str,
    repo_name: str,
    *,
    escalated: dict[int, str],
) -> None:
    """Set the escalation label; on success, update the issue cache and log once.

    A successful label update is also recorded in ``escalated`` (issue
    number → ``to_label_name``).
    """
    if update_workflow_label(
        issue_manager,
        "pr_created",
        to_label_id,
        validated_issue_number=issue["number"],
    ):
        update_issue_labels_in_cache(
            issue_manager.repo_identifier,
            issue_number=issue["number"],
            old_label=PR_CREATED_LABEL,
            new_label=to_label_name,
        )
        escalated[issue["number"]] = to_label_name
        logger.log(
            OUTPUT, "PR-health: %s #%d → %s", repo_name, issue["number"], to_label_name
        )


def _log_untrusted(repo_name: str, health: PrHealth) -> None:
    """Log at most one WARNING about untrusted input that was not acted on.

    An untrusted PR author means alerts and review comments were not checked;
    otherwise untrusted review feedback is listed by login for manual review.
    """
    if health.author_trusted is False:
        logger.warning(
            "PR-health: %s #%d: untrusted PR author @%s"
            " — review comments and alerts not checked",
            repo_name,
            health.issue_number,
            health.pr_author,
        )
    elif health.untrusted_logins:
        logger.warning(
            "PR-health: %s #%d: untrusted PR feedback from %s — review manually",
            repo_name,
            health.issue_number,
            ", ".join(f"@{login}" for login in health.untrusted_logins),
        )


def check_pr_health(
    repo_name: str,
    repo_config: dict[str, str],
    all_cached_issues: list[IssueData],
) -> dict[int, str]:
    """Run PR-health checks on the repo's status-10 issues.

    Never raises, except ``GitHubRateLimitError`` and a branch-lookup error
    outside ``(BranchLookupError, ValueError, GithubException)``, which
    propagate.

    Selected are open issues carrying the ``status-10:pr-created`` label, no
    ``ignore_labels`` label (compared ignoring case) and no open native
    blocker, regardless of assignee and of other ``status-*`` labels.

    Checks run in a fixed order — merge conflict, failing CI, alerts, review
    comments — and stop at the first hit, so each issue gets at most one
    label change per poll. Each successful escalation is written back to the
    issue cache (status-10 → target label). Without an escalation, untrusted
    input that was not acted on is logged as one WARNING line. All PR queries
    go through one run-scoped ``PullRequestCache`` and branch lookups through
    one ``BranchLookupCache``, each saved once after the loop (also when a
    rate limit ends it early).

    Args:
        repo_name: Repository config name, used only in the log lines.
        repo_config: Repository config dict containing at minimum ``repo_url``.
        all_cached_issues: All cached issues for the repo.

    Returns:
        Issue number → target label name (e.g. ``{518:
        "status-71:merge-conflict"}``) for every escalation whose label
        update succeeded; ``{}`` when nothing was escalated, there are no
        status-10 issues, or setup failed.
    """
    try:
        labels_config = load_labels_config(get_labels_config_path())
        ignore = {name.lower() for name in get_ignore_label_names(labels_config)}
        pr_issues = [
            issue
            for issue in all_cached_issues
            if issue["state"] == "open"
            and PR_CREATED_LABEL in issue["labels"]
            and ignore_reason(issue, ignore) is None
        ]
        if not pr_issues:
            return {}
        repo_url = RepoIdentifier.from_repo_url(repo_config["repo_url"]).https_url
        issue_manager = IssueManager(repo_url=repo_url)
        ci_manager = CIResultsManager(repo_url=repo_url)
        branch_cache = BranchLookupCache.load(IssueBranchManager(repo_url=repo_url))
        pr_cache = PullRequestCache.load(PullRequestManager(repo_url=repo_url))
        label_names = build_label_lookups(labels_config)["id_to_name"]
        trusted = get_trusted_commenters()
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        raise_if_rate_limited(exc)
        logger.warning("PR-health: skipping repo %s: %s", repo_name, exc)
        return {}

    escalated: dict[int, str] = {}
    try:
        for issue in pr_issues:
            health = assess_pr(
                issue,
                branch_cache=branch_cache,
                pr_cache=pr_cache,
                ci_manager=ci_manager,
                trusted=trusted,
                review_label_name=label_names["pr_review_comments"],
                created_label_name=label_names["pr_created"],
                first_hit_only=True,
            )
            if health.branch is None:
                continue
            target = escalation_target(health)
            if target is not None:
                _escalate(
                    issue,
                    issue_manager,
                    target,
                    label_names[target],
                    repo_name,
                    escalated=escalated,
                )
            else:
                _log_untrusted(repo_name, health)
    finally:
        # Keeps fetched results when a rate limit came from elsewhere; a
        # cache's own rate limit makes its save a no-op.
        try:
            pr_cache.save()
        finally:
            branch_cache.save()
    return escalated
