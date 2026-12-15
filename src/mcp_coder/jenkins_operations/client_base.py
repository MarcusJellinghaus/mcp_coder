"""Shared core of the Jenkins client."""

import logging
from collections.abc import Callable
from typing import Any, TypeVar

from jenkins import Jenkins, JenkinsException, NotFoundException, TimeoutException
from requests import Session

from .diagnostics import (
    AUTH_FAIL_RE,
    clean_jenkins_message,
    diagnose_403,
    diagnose_404,
    diagnose_artifact_404,
    diagnose_build_404,
    extract_jenkins_error,
)

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


class JenkinsError(Exception):
    """Base exception for Jenkins operations.

    All Jenkins-related errors are wrapped in this exception type.
    This keeps error handling simple while providing clear context.

    The original exception is preserved via exception chaining for debugging.
    """


class JenkinsTimeoutError(JenkinsError):
    """A Jenkins request timed out (python-jenkins ``TimeoutException``)."""


class JenkinsClientBase:
    """Shared core of JenkinsClient: server URL, probe session, error diagnosis, JSON requests.

    Subclasses set ``_client`` in ``__init__``.
    """

    _client: Jenkins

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
        ``jenkins_operations.verify_jenkins``) need no protected access of their own.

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
        relative_path: str | None = None,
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
            relative_path: Artifact being downloaded, when the failing call was an
                artifact download. Together with job_path and build_number it
                selects the artifact 404 diagnosis.

        Returns:
            JenkinsError carrying the context followed by the diagnosis.
        """
        # The raw page holds a live CSRF crumb and the username: DEBUG only, once.
        logger.debug("Raw Jenkins error for %s: %s", context, exc)

        try:
            if isinstance(exc, NotFoundException):
                if job_path and build_number is not None and relative_path is not None:
                    detail = diagnose_artifact_404(
                        self.probe_session,
                        self.base_url,
                        job_path,
                        build_number,
                        relative_path,
                    )
                elif job_path and build_number is not None:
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
            elif (match := AUTH_FAIL_RE.search(str(exc))) and match.group(1) in (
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
                detail = clean_jenkins_message(str(exc))
        except Exception:  # pylint: disable=broad-exception-caught
            # A diagnostic must never replace a real error with its own stack trace.
            logger.debug("Jenkins diagnosis failed", exc_info=True)
            detail = clean_jenkins_message(str(exc))

        error_type = (
            JenkinsTimeoutError if isinstance(exc, TimeoutException) else JenkinsError
        )
        return error_type(f"{context}: {detail}")

    def _get_json(
        self,
        item: str,
        query: str,
        context: str,
        parse: Callable[[dict[str, Any]], _T],
        job_path: str | None = None,
        build_number: int | None = None,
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
            raise self._wrap_jenkins_error(
                e, context, job_path=job_path, build_number=build_number
            ) from None
        except Exception as e:  # pylint: disable=broad-exception-caught
            raise JenkinsError(f"{context}: {e}") from e
