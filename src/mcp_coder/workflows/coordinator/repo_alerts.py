"""Change-detected log lines for a repository's open security alerts.

The coordinator logs a repo's alerts only when they change: a WARNING while
alerts are open, an INFO line when they clear or only unreadable kinds are left.
The last signature per ``owner/repo`` is kept in
``<app data>/coordinator_repo_alerts.json``. Writes are serialized by the
dispatch lock, which the cycle holds.
"""

import json
import logging
from pathlib import Path

from ...mcp_workspace_github import BaseGitHubManager, RepoIdentifier, get_repo_alerts
from ...utils.fs import write_text
from ...utils.user_app_data import get_user_app_data_dir
from ...workflow_utils.rate_limit import raise_if_rate_limited
from ..pr_health.repo_alerts import alerts_line, summarize, unreadable_line

logger = logging.getLogger(__name__)

STATE_FILE_NAME = "coordinator_repo_alerts.json"


def repo_alerts_state_path() -> Path:
    """Return the path of the coordinator's repo-alerts state file."""
    return get_user_app_data_dir("mcp_coder") / STATE_FILE_NAME


def _load_state(path: Path) -> dict[str, str]:
    """Read the last signature per repo; a missing or invalid file reads as ``{}``.

    Returns:
        Signature text keyed by ``owner/repo``.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, str)}


def log_repo_alerts(
    repo_identifier: RepoIdentifier,
    manager: BaseGitHubManager,
    *,
    force: bool,
    enabled: bool,
) -> None:
    """Log the repo's open security alerts when they changed since the last run.

    Args:
        repo_identifier: Repository whose alerts are read.
        manager: Manager of that repository, used for the cached read.
        force: Bypass the alerts cache.
        enabled: False makes this a no-op (no GitHub read, no file write).

    Raises:
        GitHubRateLimitError: If the read hit a rate limit.
    """  # noqa: DOC502 - raised by raise_if_rate_limited
    if not enabled:
        return
    full_name = repo_identifier.full_name
    try:
        summary = summarize(get_repo_alerts(manager, force=force))
    except Exception as exc:  # pylint: disable=broad-exception-caught  # visibility only; never stops the cycle
        raise_if_rate_limited(exc)
        logger.info("Security alerts in %s not read: %s", full_name, exc)
        return

    path = repo_alerts_state_path()
    state = _load_state(path)
    if state.get(full_name) == summary.signature:
        return

    text = alerts_line(summary) or "no open alerts"
    if unreadable := unreadable_line(summary):
        text = f"{text}; {unreadable}"
    level = logging.WARNING if summary.total else logging.INFO
    logger.log(level, "Security alerts in %s: %s", full_name, text)

    state[full_name] = summary.signature
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text(path, json.dumps(state, indent=2, sort_keys=True) + "\n")
    except OSError as exc:
        logger.info("Security alerts state not saved to %s: %s", path, exc)
