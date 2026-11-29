"""Classification of CI-lookup exceptions for the CI_API_ERROR lines."""

from datetime import UTC, datetime

from mcp_coder.mcp_workspace_github import GithubException


def _classify_ci_exception(exc: Exception) -> str:
    """Classify a raised CI-lookup exception for the INFO diagnostic line.

    Does not log anything itself - callers log the line so
    the ``CI_API_ERROR`` prefix stays visible at the call site.

    Returns:
        Human-readable classification string: ``"unexpected error: ..."``
        for a non-GitHub exception, a rate-limit message including status
        and reset/retry timing when GitHub rate-limited the request, or a
        GitHub auth/permission error message otherwise.
    """
    if not isinstance(exc, GithubException):
        return f"unexpected error: {exc}"

    status = exc.status
    headers = {k.lower(): v for k, v in (exc.headers or {}).items()}

    is_rate_limit = status in (403, 429) and (
        "retry-after" in headers or headers.get("x-ratelimit-remaining") == "0"
    )

    if is_rate_limit:
        retry_after = headers.get("retry-after")
        reset_epoch = headers.get("x-ratelimit-reset")
        if retry_after is not None:
            when = f"retry after {retry_after}s"
        elif reset_epoch is not None:
            reset_time = datetime.fromtimestamp(int(reset_epoch), tz=UTC)
            when = f"resets at {reset_time.isoformat()}"
        else:
            when = "reset time unknown"
        return f"GitHub rate limit hit (status {status}, {when}): {exc}"

    return f"GitHub auth/permission error (status {status}): {exc}"
