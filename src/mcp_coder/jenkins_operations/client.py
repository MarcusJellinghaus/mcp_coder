"""Jenkins job automation client.

This module provides the JenkinsClient class for interacting with Jenkins
to start jobs, check status, and monitor the queue.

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
from collections.abc import Collection, Iterable
from typing import Any, cast
from urllib.parse import quote

from jenkins import Jenkins, JenkinsException
from requests import Request
from requests.exceptions import HTTPError

from ..utils.log_utils import log_function_call
from .builds import (
    BUILD_QUERY,
    BUILDS_CAP,
    EXECUTORS_QUERY,
    PARAMETER_BUILD_FIELDS,
    QUEUE_QUERY,
    build_tree_query,
    flatten_builds,
    parse_build,
    parse_executors,
    parse_offline_nodes,
    parse_queue,
    select_builds,
    select_overview,
    validate_statuses,
)
from .client_base import JenkinsClientBase, JenkinsError
from .credentials import ENV_NAMES, JenkinsCredentialsError, get_jenkins_credentials
from .diagnostics import (
    http_error_hint,
    job_path_from_build_url,
    job_url_path,
)
from .models import BuildInfo, ExecutorSummary, JobStatus

# Setup logger
logger = logging.getLogger(__name__)


def _info_item(job_path: str, build_number: int | None = None) -> str:
    """Build the ``get_info`` item for a job, or for one of its builds.

    Segments stay unencoded: ``get_info`` applies ``quote()`` to the item itself,
    so ``feature%2Fx`` reaches Jenkins as ``feature%252Fx``.

    Args:
        job_path: Full job path from the root, e.g. "A/Executor".
        build_number: Build number, or None for the job itself.

    Returns:
        The item, e.g. "job/A/job/Executor" or "job/A/job/Executor/7".
    """
    item = "/".join(f"job/{part}" for part in job_path.split("/") if part)
    return item if build_number is None else f"{item}/{build_number}"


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
        names = ", ".join(ENV_NAMES[key] for key in e.missing)
        raise ValueError(
            f"Jenkins not configured: missing {names}. "
            "Set the environment variables or ~/.mcp_coder/config.toml [jenkins]."
        ) from None
    return JenkinsClient(server_url, username, api_token)


class JenkinsClient(JenkinsClientBase):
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
                hint = http_error_hint(code)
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
            found = flatten_builds(tree, self.base_url)
        except JenkinsException as e:
            raise self._wrap_jenkins_error(e, context, job_path=path) from None
        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            raise JenkinsError(f"{context}: {e}") from e
        return select_builds(found, limit, statuses, name_pattern)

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
            found = self._get_json(
                item,
                query,
                context,
                lambda tree: flatten_builds(tree, self.base_url),
                path,
            )
            result += select_overview(found, recent_limit)
        return result

    # No @log_function_call: the caller logs (same as get_builds_overview).
    def get_job_builds(self, job_path: str, start: int, end: int) -> list[BuildInfo]:
        """List one job's builds ``start`` to ``end - 1``, newest first, with parameters.

        Always uses ``allBuilds`` (``builds`` never pages past 100). A range past the
        end returns fewer builds or ``[]``.

        Args:
            job_path: Jenkins fullName, e.g. "A/Executor".
            start: Index of the first build, 0 being the newest.
            end: Index after the last build.

        Returns:
            Builds in Jenkins order (newest first), with ``label``.

        Raises:
            JenkinsError: For any Jenkins or transport failure; JenkinsTimeoutError
                on a timeout.
        """  # noqa: DOC502 - raised by _get_json, part of this contract
        # fullName is requested because flatten_builds reads it as the job_path.
        query = f"?tree=fullName,allBuilds[{PARAMETER_BUILD_FIELDS}]{{{start},{end}}}"
        context = f"Failed to list builds {start}-{end} of '{job_path}'"
        return self._get_json(
            _info_item(job_path),
            query,
            context,
            lambda tree: flatten_builds(tree, self.base_url),
            job_path,
        )

    # No @log_function_call: the hub polls this every 10 s; the caller logs.
    def get_executor_summary(self) -> ExecutorSummary:
        """Read busy/total executors, offline agents and the parameterised queue.

        Returns:
            The server-wide ExecutorSummary.

        Raises:
            JenkinsError: If either request fails.
        """  # noqa: DOC502 - raised by _get_json, part of this contract
        busy, total, offline_nodes = self._get_json(
            "computer",
            EXECUTORS_QUERY,
            "Failed to read Jenkins executors",
            lambda computer: (
                *parse_executors(computer),
                parse_offline_nodes(computer),
            ),
        )
        queued, labels = self._get_json(
            "queue", QUEUE_QUERY, "Failed to read the Jenkins queue", parse_queue
        )
        return ExecutorSummary(busy, total, queued, labels, offline_nodes)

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
        context = f"Failed to look up job '{job_path}'"
        try:
            info = self._client.get_info(
                item=_info_item(job_path), query="?tree=url,buildable"
            )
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

    # No @log_function_call: it logs ERROR with a traceback per failing build.
    def get_build(self, job_path: str, build_number: int) -> BuildInfo:
        """Fetch one build.

        Args:
            job_path: Jenkins fullName, e.g. "A/Executor".
            build_number: Build number.

        Returns:
            The build, with ``label`` None.

        Raises:
            JenkinsError: For any Jenkins or transport failure.
        """  # noqa: DOC502 - raised by _get_json, part of this contract
        return self._get_json(
            _info_item(job_path, build_number),
            BUILD_QUERY,
            f"Failed to get build '{job_path}' #{build_number}",
            lambda build: parse_build(build, job_path, self.base_url),
            job_path,
            build_number,
        )

    # No @log_function_call: it logs ERROR with a traceback per failing build.
    def get_build_artifacts(self, job_path: str, build_number: int) -> list[str]:
        """List the archived artifacts of one build.

        Args:
            job_path: Jenkins fullName, e.g. "A/Executor".
            build_number: Build number.

        Returns:
            Artifact paths relative to the build's artifact root, in Jenkins
            order; empty when there are none.

        Raises:
            JenkinsError: For any Jenkins or transport failure.
        """  # noqa: DOC502 - raised by _get_json, part of this contract
        return self._get_json(
            _info_item(job_path, build_number),
            "?tree=artifacts[relativePath]",
            f"Failed to list artifacts of '{job_path}' #{build_number}",
            lambda info: [str(a["relativePath"]) for a in info.get("artifacts") or []],
            job_path,
            build_number,
        )

    # No @log_function_call: it would log the whole artifact.
    def download_artifact(
        self, job_path: str, build_number: int, relative_path: str
    ) -> bytes:
        """Download one archived artifact of a build.

        Uses ``jenkins_request`` rather than ``get_build_artifact_as_bytes``,
        so a missing artifact gets the artifact-404 diagnosis.

        Args:
            job_path: Jenkins fullName; URL-encoded segments (``feature%2Fx``)
                are kept as-is and encoded again for the URL.
            build_number: Build number.
            relative_path: Artifact path as listed by get_build_artifacts.

        Returns:
            The artifact content, undecoded.

        Raises:
            JenkinsError: For any Jenkins or transport failure.
        """
        url = (
            f"{self.base_url}{job_url_path(job_path)}/{build_number}"
            f"/artifact/{quote(relative_path)}"
        )
        context = (
            f"Failed to download artifact '{relative_path}' of "
            f"'{job_path}' #{build_number}"
        )
        try:
            response = self._client.jenkins_request(Request("GET", url))
        except JenkinsException as e:
            raise self._wrap_jenkins_error(
                e,
                context,
                job_path=job_path,
                build_number=build_number,
                relative_path=relative_path,
            ) from None
        except Exception as e:  # pylint: disable=broad-exception-caught
            raise JenkinsError(f"{context}: {e}") from e
        # self._client is untyped: bytes() keeps the return type honest.
        return bytes(response.content)

    # No @log_function_call: it would log the console text; the hub calls it
    # every few minutes.
    def get_console_progress(
        self, job_path: str, build_number: int, start: int
    ) -> tuple[str, int, bool]:
        """Fetch a build's console text from byte offset ``start`` (logText/progressiveText).

        Args:
            job_path: Jenkins fullName; URL-encoded segments (``feature%2Fx``)
                are kept as-is and encoded again for the URL.
            build_number: Build number.
            start: Byte offset to read from; 0 for the whole log.

        Returns:
            (text, size, more): the text after ``start``; ``X-Text-Size``, the
            byte offset after that text (next ``start``); ``X-More-Data`` is true
            (the build is still writing).

        Raises:
            JenkinsError: For any Jenkins or transport failure, or a malformed size.
        """
        url = (
            f"{self.base_url}{job_url_path(job_path)}/{build_number}"
            f"/logText/progressiveText?start={start}"
        )
        context = f"Failed to read console progress of '{job_path}' #{build_number}"
        try:
            response = self._client.jenkins_request(Request("GET", url))
            # self._client is untyped: bytes() keeps the type honest.
            body = bytes(response.content)
            size = int(response.headers.get("X-Text-Size", start + len(body)))
            more = str(response.headers.get("X-More-Data", "")).lower() == "true"
        except JenkinsException as e:
            raise self._wrap_jenkins_error(
                e, context, job_path=job_path, build_number=build_number
            ) from None
        except Exception as e:  # pylint: disable=broad-exception-caught
            raise JenkinsError(f"{context}: {e}") from e
        return body.decode("utf-8", errors="replace"), size, more
