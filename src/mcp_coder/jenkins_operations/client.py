"""Jenkins job automation client.

This module provides the JenkinsClient class for interacting with Jenkins
to start jobs, check status, and monitor the queue.

Configuration:
    ~/.mcp_coder/config.toml:
        [jenkins]
        server_url = "https://jenkins.example.com:8080"
        username = "jenkins-user"
        api_token = "your-api-token"

    Environment Variables (override config):
        JENKINS_URL, JENKINS_USER, JENKINS_TOKEN

Limitations:
    - All errors wrapped as JenkinsError (check error message for details)
    - Queue items may expire if queried long after job completion

Example:
    >>> from mcp_coder.jenkins_operations import JenkinsClient
    >>> client = JenkinsClient("http://jenkins:8080", "user", "token")
    >>> queue_id = client.start_job("my-job", {"PARAM": "value"})
    >>> status = client.get_job_status(queue_id)
    >>> print(status)
    Job #42: SUCCESS (1234ms)
"""

import logging
import re
from collections.abc import Callable, Collection, Iterable
from typing import Any, TypeVar, cast

from jenkins import Jenkins, JenkinsException, NotFoundException
from requests import Request, Session
from requests.exceptions import HTTPError

from ..utils.log_utils import log_function_call
from ..utils.user_config import get_config_values
from .builds import (
    BUILDS_CAP,
    EXECUTORS_QUERY,
    QUEUE_QUERY,
    build_tree_query,
    flatten_builds,
    parse_executors,
    parse_queue,
    select_builds,
    select_overview,
    validate_statuses,
)
from .diagnostics import (
    diagnose_403,
    diagnose_404,
    diagnose_build_404,
    extract_jenkins_error,
    job_path_from_build_url,
    job_url_path,
)
from .models import BuildInfo, ExecutorSummary, JobStatus

# Setup logger
logger = logging.getLogger(__name__)

_T = TypeVar("_T")

# The literal message python-jenkins builds in jenkins_request() for 401/403/500
# before it discards the response object: it captures the status and the reason
# but labels all three "Possibly authentication failed".
_AUTH_FAIL_RE = re.compile(r"Possibly authentication failed \[(\d+)\](?::[ \t]*(.*))?")


def _clean_jenkins_message(text: str) -> str:
    """Reduce a python-jenkins message to one accurate line plus any error sentence.

    Two things need removing. python-jenkins appends the whole response body -
    typically a ~60-line Jenkins HTML error page - to its own one-line message,
    and that message guesses "Possibly authentication failed" for every one of
    401, 403 and 500. The guess is wrong for all three: 403 is authorization
    and 500 is a server fault. Keep the status and the reason, drop the guess.

    Args:
        text: The exception message, i.e. str(JenkinsException).

    Returns:
        A single line - "<status> <reason>" for the messages python-jenkins
        builds from a response, the original first line otherwise - with the
        error sentence extracted from the body appended in quotes when there
        is one.
    """
    head, _sep, body = text.partition("\n")
    if match := _AUTH_FAIL_RE.search(head):
        reason = (match.group(2) or "").strip()
        head = f"{match.group(1)} {reason}".strip()
    extracted = extract_jenkins_error(body) if body else None
    return f'{head} - "{extracted}"' if extracted else head


def _http_error_hint(status_code: int) -> str:
    """Return a human-readable hint for known HTTP status codes.

    Args:
        status_code: HTTP status code from the response.

    Returns:
        Hint string with leading space and parens, or empty string if unknown.
    """
    hints = {409: " (job may be disabled, already queued, or running)"}
    return hints.get(status_code, "")


class JenkinsError(Exception):
    """Base exception for Jenkins operations.

    All Jenkins-related errors are wrapped in this exception type.
    This keeps error handling simple while providing clear context.

    The original exception is preserved via exception chaining for debugging.
    """


def get_jenkins_config() -> dict[str, str | None]:
    """Get Jenkins configuration from environment or config file.

    Priority: Environment variables > Config file > None

    Environment Variables:
        JENKINS_URL: Jenkins server URL with port
        JENKINS_USER: Jenkins username
        JENKINS_TOKEN: Jenkins API token

    Config File (~/.mcp_coder/config.toml):
        [jenkins]
        server_url = "https://jenkins.example.com:8080"
        username = "user"
        api_token = "token"

    Returns:
        Dict with keys: server_url, username, api_token
        Values are None if not configured

    Note:
        test_job is NOT included here - it's only for integration tests
        and is handled separately in the test fixture.
    """
    # get_config_values automatically checks environment variables first
    config = get_config_values(
        [
            ("jenkins", "server_url", None),
            ("jenkins", "username", None),
            ("jenkins", "api_token", None),
        ]
    )

    return {
        "server_url": (
            config[("jenkins", "server_url")]
            if isinstance(config[("jenkins", "server_url")], str)
            else None
        ),
        "username": (
            config[("jenkins", "username")]
            if isinstance(config[("jenkins", "username")], str)
            else None
        ),
        "api_token": (
            config[("jenkins", "api_token")]
            if isinstance(config[("jenkins", "api_token")], str)
            else None
        ),
    }


# Setting key -> the environment variable that overrides it.
_ENV_NAMES = {
    "server_url": "JENKINS_URL",
    "username": "JENKINS_USER",
    "api_token": "JENKINS_TOKEN",  # nosec B105 - a variable name, not a secret
}


class JenkinsCredentialsError(ValueError):
    """Jenkins settings missing; ``missing`` names the setting keys."""

    def __init__(self, missing: list[str]) -> None:
        """Build the error from the missing setting keys.

        Args:
            missing: Setting keys (``server_url``, ``username``, ``api_token``)
                that are absent or blank, in that order.
        """
        self.missing = missing
        super().__init__(
            f"Jenkins configuration incomplete. Missing: {', '.join(missing)}\n"
            "Set via environment variables (JENKINS_URL, JENKINS_USER, JENKINS_TOKEN) "
            "or config file [jenkins] section"
        )


def get_jenkins_credentials() -> tuple[str, str, str]:
    """Get Jenkins credentials from environment or config file.

    Priority: Environment variables > Config file. Values are stripped; absent,
    empty and whitespace-only values count as missing.

    Returns:
        Tuple of (server_url, username, api_token).

    Raises:
        JenkinsCredentialsError: If any credential is missing.
    """
    config = get_jenkins_config()
    values = {key: (config.get(key) or "").strip() for key in _ENV_NAMES}
    missing = [key for key, value in values.items() if not value]
    if missing:
        raise JenkinsCredentialsError(missing)
    return values["server_url"], values["username"], values["api_token"]


def create_jenkins_client() -> "JenkinsClient":
    """Create a JenkinsClient from the configured credentials.

    Returns:
        The client.

    Raises:
        ValueError: If credentials are missing (message names the environment
            variables), or if JenkinsClient rejects them.
    """
    try:
        server_url, username, api_token = get_jenkins_credentials()
    except JenkinsCredentialsError as e:
        names = ", ".join(_ENV_NAMES[key] for key in e.missing)
        raise ValueError(
            f"Jenkins not configured: missing {names}. "
            "Set the environment variables or ~/.mcp_coder/config.toml [jenkins]."
        ) from None
    return JenkinsClient(server_url, username, api_token)


class JenkinsClient:
    """Jenkins job automation client.

    Provides methods to start jobs, check status, and monitor queue.
    Uses python-jenkins library for API communication.
    """

    def __init__(self, server_url: str, username: str, api_token: str) -> None:
        """Initialize Jenkins client with credentials.

        Timeout: Fixed 30 seconds for all operations (not configurable).

        Args:
            server_url: Jenkins server URL (e.g., "http://jenkins:8080")
            username: Jenkins username
            api_token: Jenkins API token

        Raises:
            ValueError: If any required parameter is None or empty
        """
        # Validate required parameters
        if not server_url or (isinstance(server_url, str) and not server_url.strip()):
            raise ValueError("server_url is required")

        if not username or (isinstance(username, str) and not username.strip()):
            raise ValueError("username is required")

        if not api_token or (isinstance(api_token, str) and not api_token.strip()):
            raise ValueError("api_token is required")

        # Create Jenkins client with fixed 30-second timeout
        self._client = Jenkins(
            server_url, username=username, password=api_token, timeout=30
        )

    @property
    def base_url(self) -> str:
        """Jenkins server URL with no trailing slash.

        python-jenkins has no public accessor for the server URL, and always
        appends a trailing slash to whatever was configured.

        Returns:
            Server URL without a trailing slash, e.g. "http://jenkins:8080".
        """
        return str(self._client.server).rstrip("/")

    @property
    def probe_session(self) -> Session:
        """python-jenkins' own requests session, with auth resolved on first access.

        Diagnostic probes must reuse this session rather than create their own:
        Jenkins.__init__ configures it with a retry adapter, honours
        PYTHONHTTPSVERIFY=0 and injects JENKINS_API_EXTRA_HEADERS. A probe on a
        fresh session inherits none of that and would misreport transport
        problems (self-signed cert, proxy header) as permission problems.

        This is the public probe seam: it is the one place that reaches into
        python-jenkins' internals, so callers (``_wrap_jenkins_error``,
        ``cli.commands.verify_jenkins``) need no protected access of their own.

        Returns:
            The library's session, authenticated where possible.
        """
        # pylint: disable=protected-access
        # python-jenkins resolves auth lazily inside _maybe_add_auth() on the first
        # request. Diagnostic probes reuse this session directly and would otherwise
        # go out anonymous and misreport a false 401/403, so resolve it here instead.
        # _auths[0] is the basic-auth entry when username and password are supplied
        # (kerberos, when installed, is appended at index 1) and both are validated
        # non-empty in __init__. Reading it here rather than calling _maybe_add_auth()
        # also avoids the live GET /api/json that method issues when
        # requests_kerberos is installed.
        session: Session = self._client._session
        if session.auth is None:
            auths = getattr(self._client, "_auths", None)
            try:
                session.auth = auths[0][1]  # type: ignore[index]
            except (TypeError, IndexError, KeyError):
                # Unexpected python-jenkins internals: probe unauthenticated rather
                # than turning a diagnostic into a crash.
                logger.debug("Could not resolve python-jenkins session auth")
        return session

    def _wrap_jenkins_error(
        self,
        exc: JenkinsException,
        context: str,
        job_path: str | None = None,
        build_number: int | None = None,
    ) -> JenkinsError:
        """Compose a clean, diagnosed JenkinsError for a python-jenkins failure.

        Returns the exception instead of raising it, so that ``from None`` stays
        visible at the raise site: breaking the chain is what keeps the raw
        Jenkins HTML page out of the traceback.

        Args:
            exc: The exception python-jenkins raised.
            context: Call-context prefix, e.g. "Failed to start job 'x'".
            job_path: Job path involved, when there is one. Enables the 404
                ancestor walk; omitted for queue-item lookups.
            build_number: Build being fetched, when the failing call was a build
                lookup rather than a job lookup. A build 404 has a second
                explanation - a discarded build record - that a job 404 does not.

        Returns:
            JenkinsError carrying the context followed by the diagnosis.
        """
        # The raw page holds a live CSRF crumb and the username: DEBUG only, once.
        logger.debug("Raw Jenkins error for %s: %s", context, exc)

        try:
            if isinstance(exc, NotFoundException):
                if job_path and build_number is not None:
                    detail = diagnose_build_404(
                        self.probe_session, self.base_url, job_path, build_number
                    )
                elif job_path:
                    detail = diagnose_404(self.probe_session, self.base_url, job_path)
                else:
                    detail = (
                        "404 - the queue item was not found (it may have expired) "
                        "or is not readable"
                    )
            elif (match := _AUTH_FAIL_RE.search(str(exc))) and match.group(1) in (
                "401",
                "403",
            ):
                # Pass on the sentence python-jenkins appended: when every probe
                # succeeds (e.g. Job/Build missing on the executor) it is the only
                # evidence naming the cause, and diagnose_403 must not discard it.
                _head, _sep, body = str(exc).partition("\n")
                detail = diagnose_403(
                    self.probe_session,
                    self.base_url,
                    extract_jenkins_error(body) if body else None,
                )
            else:
                # 500 and everything else: no permission question to answer.
                detail = _clean_jenkins_message(str(exc))
        except Exception:  # pylint: disable=broad-exception-caught
            # A diagnostic must never replace a real error with its own stack trace.
            logger.debug("Jenkins diagnosis failed", exc_info=True)
            detail = _clean_jenkins_message(str(exc))

        return JenkinsError(f"{context}: {detail}")

    @log_function_call
    def start_job(
        self,
        job_path: str,
        params: dict[str, Any] | None = None,
        token: str | None = None,
    ) -> int:
        """Start a Jenkins job and return queue ID.

        Args:
            job_path: Jenkins job path (e.g., "folder/job-name")
            params: Optional job parameters dict
            token: Optional per-job build authentication token
                   (configured in Jenkins job under "Trigger builds remotely")

        Returns:
            Queue ID for tracking the job

        Raises:
            ValueError: If params is not None and not a dict
            JenkinsError: For any Jenkins API errors
        """
        # Validate params type
        if params is not None and not isinstance(params, dict):
            raise ValueError("params must be a dict")

        # Default params to empty dict
        if params is None:
            params = {}

        try:
            # Start the job and get queue ID
            # Pass token to build_job - it will append it to the URL if provided
            queue_id_result = self._client.build_job(
                job_path, parameters=params, token=token
            )
            # Cast to int as build_job returns the queue ID
            queue_id = cast(int, queue_id_result)
            logger.debug(
                "Job started successfully",
                extra={"job_path": job_path, "queue_id": queue_id},
            )
            return queue_id
        except JenkinsException as e:
            # python-jenkins converts 401/403/404/500 into its own exception types
            # before they can surface as HTTPError, so this branch must come first.
            raise self._wrap_jenkins_error(
                e, f"Failed to start job '{job_path}'", job_path
            ) from None
        except HTTPError as e:
            # HTTP errors: build a clean message without the full URL
            if e.response is not None:
                code = e.response.status_code
                reason = e.response.reason
                hint = _http_error_hint(code)
                msg = f"Failed to start job '{job_path}': {code} {reason}{hint}"
            else:
                msg = f"Failed to start job '{job_path}': {str(e)}"
            raise JenkinsError(msg) from e
        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            # Wrap all exceptions as JenkinsError with context
            raise JenkinsError(f"Failed to start job '{job_path}': {str(e)}") from e

    @log_function_call
    def get_job_status(self, queue_id: int) -> JobStatus:
        """Get job status by queue ID.

        Args:
            queue_id: Queue ID returned from start_job()

        Returns:
            JobStatus dataclass with current status information

        Raises:
            JenkinsError: For any Jenkins API errors
        """
        # Which lookup is in flight, so a 404 can name the right thing. None
        # until the build is known: up to that point only the queue item can 404.
        build_lookup: tuple[str, int] | None = None
        try:
            # Get queue item information
            item = self._client.get_queue_item(queue_id)

            # Check if job has started (has executable)
            if item.get("executable"):
                executable = item["executable"]
                build_number = executable["number"]
                url = executable.get("url")

                # Full job path (folders included) from the build URL; the
                # task name is only the last segment
                job_path = (
                    job_path_from_build_url(url) if isinstance(url, str) else None
                )
                if not job_path:
                    task_dict: dict[str, Any] = item.get("task", {})
                    job_path = task_dict.get("name", "")

                build_lookup = (job_path, build_number)
                build_info = self._client.get_build_info(job_path, build_number)

                result = build_info.get("result")
                duration = build_info.get("duration")

                # Determine status
                if result is None:
                    # Job is still running
                    status = "running"
                    duration_ms = None
                else:
                    # Job completed with result (SUCCESS, FAILURE, ABORTED, etc.)
                    status = result
                    duration_ms = duration if duration != 0 else None

                return JobStatus(
                    status=status,
                    build_number=build_number,
                    duration_ms=duration_ms,
                    url=url,
                )
            else:
                # Job is still queued
                return JobStatus(
                    status="queued",
                    build_number=None,
                    duration_ms=None,
                    url=None,
                )

        except JenkinsException as e:
            # Before the build is known there is no path to walk, so a 404 can
            # only be the queue item; afterwards it is the build lookup, which
            # has its own diagnosis.
            raise self._wrap_jenkins_error(
                e,
                f"Failed to get status for queue_id {queue_id}",
                job_path=build_lookup[0] if build_lookup else None,
                build_number=build_lookup[1] if build_lookup else None,
            ) from None
        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            # Wrap all exceptions as JenkinsError with context
            raise JenkinsError(
                f"Failed to get status for queue_id {queue_id}: {str(e)}"
            ) from e

    @log_function_call
    def get_recent_builds(
        self,
        limit: int = 100,
        path: str | None = None,
        statuses: Collection[str] | None = None,
        name_pattern: re.Pattern[str] | None = None,
    ) -> list[BuildInfo]:
        """List the newest builds across all jobs, in one request.

        The ``tree=`` query only reaches MAX_DEPTH levels of nested jobs
        (folders and multibranch projects count); deeper jobs are not reported.

        ``limit`` is a window over the newest builds across all jobs: builds are
        merged, sorted newest first and truncated to ``limit``, and only then
        filtered by ``statuses``. ``name_pattern`` is applied before the
        window, so ``limit`` counts matching builds only; with a pattern, up to
        ``max(limit, 100)`` builds per job are scanned. A ``limit`` above 100
        switches the query to ``allBuilds``, which may be slow on large servers.

        Args:
            limit: Number of newest builds to consider.
            path: Full job or folder path from the root, e.g. "A/B". None
                lists the whole server. A job path lists that job's builds.
            statuses: Statuses to keep (see builds.VALID_STATUSES), or None/empty
                for all.
            name_pattern: Regex searched in each build's display name, or
                None for all.

        Returns:
            BuildInfo list, newest first, at most ``limit`` entries.

        Raises:
            ValueError: If ``limit`` is below 1 or a status is unknown (before
                any request is sent).
            JenkinsError: For any Jenkins or transport failure, including a
                missing job or folder.
        """
        if limit < 1:
            raise ValueError(f"limit must be at least 1, got {limit}")
        validate_statuses(statuses)
        # Unencoded on purpose: get_info applies quote() to item itself.
        item = (
            "/".join(f"job/{part}" for part in path.split("/") if part) if path else ""
        )
        context = (
            f"Failed to list builds under '{path}'" if path else "Failed to list builds"
        )
        fetch = max(limit, BUILDS_CAP) if name_pattern is not None else limit
        try:
            tree = self._client.get_info(item=item, query=build_tree_query(fetch))
            found = flatten_builds(tree)
        except JenkinsException as e:
            raise self._wrap_jenkins_error(e, context, job_path=path) from None
        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            raise JenkinsError(f"{context}: {e}") from e
        return select_builds(found, limit, statuses, name_pattern)

    def _get_json(
        self,
        item: str,
        query: str,
        context: str,
        parse: Callable[[dict[str, Any]], _T],
        job_path: str | None = None,
    ) -> _T:
        """Request ``item`` with ``query`` and parse the JSON response.

        Returns:
            What ``parse`` returns for the response.

        Raises:
            JenkinsError: For any Jenkins, transport or parse failure.
        """
        try:
            return parse(self._client.get_info(item=item, query=query))
        except JenkinsException as e:
            raise self._wrap_jenkins_error(e, context, job_path=job_path) from None
        except Exception as e:  # pylint: disable=broad-exception-caught
            raise JenkinsError(f"{context}: {e}") from e

    # No @log_function_call: the hub polls this every 10 s; the caller logs.
    def get_builds_overview(
        self, paths: Iterable[str], recent_limit: int
    ) -> list[BuildInfo]:
        """List running builds (up to BUILDS_CAP) plus the newest finished, per job.

        Args:
            paths: Job paths, e.g. "A/Executor"; repeats are queried once.
            recent_limit: Newest finished builds to keep per path.

        Returns:
            Builds with ``label``, by path in input order, newest first per path.

        Raises:
            ValueError: If ``recent_limit`` is negative, before any request.
            JenkinsError: If any path fails; no partial result.
        """  # noqa: DOC502 - raised by _get_json, part of this contract
        if recent_limit < 0:
            raise ValueError(f"recent_limit must be at least 0, got {recent_limit}")
        query = build_tree_query(BUILDS_CAP, parameters=True)
        result: list[BuildInfo] = []
        for path in dict.fromkeys(paths):
            # Unencoded on purpose: get_info applies quote() to item itself.
            item = "/".join(f"job/{part}" for part in path.split("/") if part)
            context = f"Failed to list builds under '{path}'"
            found = self._get_json(item, query, context, flatten_builds, path)
            result += select_overview(found, recent_limit)
        return result

    # No @log_function_call: the hub polls this every 10 s; the caller logs.
    def get_executor_summary(self) -> ExecutorSummary:
        """Read busy/total executors and the parameterised queue items.

        Returns:
            The server-wide ExecutorSummary.

        Raises:
            JenkinsError: If either request fails.
        """  # noqa: DOC502 - raised by _get_json, part of this contract
        busy, total = self._get_json(
            "computer",
            EXECUTORS_QUERY,
            "Failed to read Jenkins executors",
            parse_executors,
        )
        queued, labels = self._get_json(
            "queue", QUEUE_QUERY, "Failed to read the Jenkins queue", parse_queue
        )
        return ExecutorSummary(busy, total, queued, labels)

    # No @log_function_call: it logs ERROR with a traceback before re-raising, and a
    # wrong executor_job_path must end the coordinator run with one error line.
    def get_job_url(self, job_path: str) -> str:
        """Return the URL Jenkins reports for a job.

        The URL is the identity of the job: two spellings of one path resolve to it.

        Uses ``get_info`` rather than ``get_job_info``, which turns a 404 into a
        plain JenkinsException and so loses the 404 diagnosis.

        Args:
            job_path: Full job path from the root, e.g. "A/Executor".

        Returns:
            The job URL as Jenkins reports it, e.g.
            "http://jenkins:8080/job/A/job/Executor/".

        Raises:
            JenkinsError: For any Jenkins or transport failure (a 404 carries the
                diagnose_404 diagnosis), or when the path is not a job (e.g. a folder).
        """
        # Unencoded on purpose: get_info applies quote() to item itself.
        item = "/".join(f"job/{part}" for part in job_path.split("/") if part)
        context = f"Failed to look up job '{job_path}'"
        try:
            info = self._client.get_info(item=item, query="?tree=url,buildable")
        except JenkinsException as e:
            raise self._wrap_jenkins_error(e, context, job_path=job_path) from None
        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            raise JenkinsError(f"{context}: {e}") from e
        # Only jobs report "buildable"; folders, multibranch projects and the root don't.
        is_job = isinstance(info, dict) and "buildable" in info
        url = info.get("url") if is_job else None
        if not isinstance(url, str):
            raise JenkinsError(
                f"{context}: not a job (a folder or other item); "
                "executor_job_path must name a job"
            )
        return url

    # No @log_function_call: it would log the whole console log.
    def get_console_output(self, job_path: str, build_number: int) -> str:
        """Fetch the full console log of one build.

        Uses ``jenkins_open`` rather than ``get_build_console_output``, which
        hides 404s, so a missing build gets the build-404 diagnosis.

        Args:
            job_path: Jenkins fullName; URL-encoded segments (``feature%2Fx``)
                are kept as-is and encoded again for the URL.
            build_number: Build number.

        Returns:
            The whole console log.

        Raises:
            JenkinsError: For any Jenkins or transport failure.
        """
        url = f"{self.base_url}{job_url_path(job_path)}/{build_number}/consoleText"
        context = f"Failed to get console output for '{job_path}' #{build_number}"
        try:
            text = str(self._client.jenkins_open(Request("GET", url)))
        except JenkinsException as e:
            raise self._wrap_jenkins_error(
                e, context, job_path=job_path, build_number=build_number
            ) from None
        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            raise JenkinsError(f"{context}: {e}") from e
        logger.debug(
            "Fetched console output",
            extra={
                "job_path": job_path,
                "build_number": build_number,
                "length": len(text),
            },
        )
        return text
