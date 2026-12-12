"""Tests for the Jenkins 404 diagnostics (job, build and artifact).

No network: every probe runs against a ``Mock(spec=Session)`` whose ``get()``
is keyed by URL.
"""

from typing import cast
from unittest.mock import Mock

import pytest
from requests import RequestException

from mcp_coder.jenkins_operations.diagnostics import (
    DOCS_POINTER,
    diagnose_404,
    diagnose_artifact_404,
    diagnose_build_404,
)

from .conftest import BASE_URL, _response, _session


class TestDiagnose404:
    """Tests for diagnose_404."""

    def test_readable_folder_narrows_to_one_segment(self) -> None:
        """The deepest readable ancestor and the unreadable segment are both named."""
        session = _session(
            {f"{BASE_URL}/job/Windows-Agents/api/json": _response(200, "{}")}
        )

        message = diagnose_404(session, BASE_URL, "Windows-Agents/Executor")

        assert "Windows-Agents" in message
        assert "'Executor'" in message
        assert "Job/Read" in message
        assert message.endswith(DOCS_POINTER)

    @pytest.mark.parametrize("status", [401, 403, 404])
    def test_nothing_readable(self, status: int) -> None:
        """When every ancestor was reached and refused the message says so.

        401/403/404 are all answers: Jenkins reached a verdict, so concluding
        that nothing in the path is readable is backed by evidence.
        """
        session = _session(
            {
                f"{BASE_URL}/job/A/job/B/api/json": _response(status, ""),
                f"{BASE_URL}/job/A/api/json": _response(status, ""),
            }
        )

        message = diagnose_404(session, BASE_URL, "A/B/C")

        assert "no folder in that path is readable" in message
        assert message.endswith(DOCS_POINTER)

    @pytest.mark.parametrize("status", [500, 503])
    def test_server_error_ancestor_is_undetermined_not_unreadable(
        self, status: int
    ) -> None:
        """A 5xx is not a permission verdict, so none may be reported.

        Regression guard for inferring "unreadable" from "not 200": a Jenkins
        restart would otherwise send the operator into the authorization
        matrix for a server that was simply down.
        """
        session = _session(
            {
                f"{BASE_URL}/job/A/job/B/api/json": _response(status, ""),
                f"{BASE_URL}/job/A/api/json": _response(status, ""),
            }
        )

        message = diagnose_404(session, BASE_URL, "A/B/C")

        assert "could not be determined" in message
        assert f"returned HTTP {status}" in message
        # The deepest unreached ancestor is the one worth naming: it is the
        # narrowest thing the walk failed to establish.
        assert "the probe of 'A/B'" in message
        assert "the probe of 'A'" not in message
        assert "no folder in that path is readable" not in message
        assert "lacks Job/Read" not in message
        assert message.endswith(DOCS_POINTER)

    @pytest.mark.parametrize("status", [401, 403, 404])
    def test_readable_ancestor_names_a_denied_segment(self, status: int) -> None:
        """A definite answer on both sides narrows the search to one segment."""
        session = _session(
            {
                f"{BASE_URL}/job/A/job/B/api/json": _response(status, ""),
                f"{BASE_URL}/job/A/api/json": _response(200, "{}"),
            }
        )

        message = diagnose_404(session, BASE_URL, "A/B/C")

        assert "the folder 'A' is readable; 'B' under it is not" in message
        assert "lacks Job/Read" in message
        assert "could not be determined" not in message

    @pytest.mark.parametrize("status", [500, 503])
    def test_readable_ancestor_does_not_blame_an_unreached_segment(
        self, status: int
    ) -> None:
        """A 5xx on 'A/B' is no evidence that 'B' is unreadable.

        Regression guard for returning as soon as any ancestor answers 200: 'A'
        answering says nothing about 'B', whose own probe never reached a
        verdict, yet the operator would be sent to grant Job/Read on it.
        """
        session = _session(
            {
                f"{BASE_URL}/job/A/job/B/api/json": _response(status, ""),
                f"{BASE_URL}/job/A/api/json": _response(200, "{}"),
            }
        )

        message = diagnose_404(session, BASE_URL, "A/B/C")

        assert "the folder 'A' is readable" in message
        assert "could not be determined" in message
        assert "the probe of 'A/B'" in message
        assert f"returned HTTP {status}" in message
        assert "under it is not" not in message
        assert "lacks Job/Read" not in message
        assert message.endswith(DOCS_POINTER)

    def test_readable_ancestor_does_not_blame_an_unreachable_segment(self) -> None:
        """A transport failure on 'A/B' is likewise no verdict on 'B'."""
        session = _session(
            {
                f"{BASE_URL}/job/A/job/B/api/json": RequestException(
                    "connection refused"
                ),
                f"{BASE_URL}/job/A/api/json": _response(200, "{}"),
            }
        )

        message = diagnose_404(session, BASE_URL, "A/B/C")

        assert "the folder 'A' is readable" in message
        assert "could not be determined" in message
        assert "did not complete" in message
        assert "connection refused" in message
        assert "lacks Job/Read" not in message

    def test_single_segment_path_claims_only_what_was_probed(self) -> None:
        """A leaf-only path has no ancestor, so nothing may be claimed about one.

        Regression guard: asserting "no part of that path is readable" here
        would be a diagnosis with zero evidence behind it - no probe ran - and
        an unreadable-root claim is exactly the kind of confidently wrong
        message this module exists to replace.
        """
        session = _session({})

        message = diagnose_404(session, BASE_URL, "Executor")

        assert "top-level job" in message
        assert "readable" not in message
        assert "Job/Read" in message
        assert "Check both" in message
        assert message.endswith(DOCS_POINTER)
        cast(Mock, session).get.assert_not_called()


class TestDiagnoseBuild404:
    """Tests for diagnose_build_404."""

    def test_readable_job_blames_the_build_record(self) -> None:
        """The job answers, so Job/Read is granted and only the build is gone."""
        session = _session(
            {
                f"{BASE_URL}/job/Windows-Agents/job/Executor/api/json": _response(
                    200, "{}"
                )
            }
        )

        message = diagnose_build_404(session, BASE_URL, "Windows-Agents/Executor", 42)

        assert "build #42" in message
        assert "Windows-Agents/Executor" in message
        assert "log rotation" in message
        # A permission remedy here would be the wrong turn.
        assert "Job/Read" not in message
        assert DOCS_POINTER not in message

    def test_unreadable_job_delegates_to_the_ancestor_walk(self) -> None:
        """When the job itself 404s the build number explains nothing."""
        session = _session(
            {
                f"{BASE_URL}/job/Windows-Agents/job/Executor/api/json": _response(404),
                f"{BASE_URL}/job/Windows-Agents/api/json": _response(200, "{}"),
            }
        )

        message = diagnose_build_404(session, BASE_URL, "Windows-Agents/Executor", 42)

        assert "'Windows-Agents'" in message
        assert "'Executor'" in message
        assert "Job/Read" in message
        assert "build #42" not in message
        assert message.endswith(DOCS_POINTER)

    def test_transport_failure_falls_back_to_the_job_diagnosis(self) -> None:
        """A probe that never completed must not be read as a readable job.

        Nor as an unreadable one: with both requests refused, nothing at all
        was established about the path, so the message must say the probes did
        not complete rather than blame Job/Read.
        """
        session = _session(
            {
                f"{BASE_URL}/job/Windows-Agents/job/Executor/api/json": RequestException(
                    "connection refused"
                ),
                f"{BASE_URL}/job/Windows-Agents/api/json": RequestException(
                    "connection refused"
                ),
            }
        )

        message = diagnose_build_404(session, BASE_URL, "Windows-Agents/Executor", 42)

        assert "could not be determined" in message
        assert "did not complete" in message
        assert "connection refused" in message
        assert "no folder in that path is readable" not in message
        assert "lacks Job/Read" not in message
        assert "build #42" not in message


class TestDiagnoseArtifact404:
    """Tests for diagnose_artifact_404."""

    BUILD_URL = f"{BASE_URL}/job/Windows-Agents/job/Executor/42/api/json"
    ARTIFACT = "logs/run.log"

    def test_readable_build_blames_the_artifact(self) -> None:
        """The build answers, so the path or artifact retention is the cause."""
        session = _session({self.BUILD_URL: _response(200, "{}")})

        message = diagnose_artifact_404(
            session, BASE_URL, "Windows-Agents/Executor", 42, self.ARTIFACT
        )

        assert self.ARTIFACT in message
        assert "#42" in message
        assert "artifact retention" in message
        # A permission remedy here would be the wrong turn.
        assert "Job/Read" not in message
        assert DOCS_POINTER not in message

    def test_missing_build_delegates_to_the_build_diagnosis(self) -> None:
        """When the build itself 404s, the build diagnosis applies."""
        session = _session(
            {
                self.BUILD_URL: _response(404),
                f"{BASE_URL}/job/Windows-Agents/job/Executor/api/json": _response(
                    200, "{}"
                ),
            }
        )

        message = diagnose_artifact_404(
            session, BASE_URL, "Windows-Agents/Executor", 42, self.ARTIFACT
        )

        assert "build #42" in message
        assert "log rotation" in message

    def test_transport_failure_claims_no_permission_verdict(self) -> None:
        """A build probe that never completed proves nothing either way."""
        session = _session({self.BUILD_URL: RequestException("connection refused")})

        message = diagnose_artifact_404(
            session, BASE_URL, "Windows-Agents/Executor", 42, self.ARTIFACT
        )

        assert "could not be determined" in message
        assert "did not complete" in message
        assert "connection refused" in message
        assert "Job/Read" not in message
