"""Tests for Jenkins operation models."""

import dataclasses

import pytest

from mcp_coder.jenkins_operations.models import ExecutorSummary, JobStatus


class TestJobStatus:
    """Tests for JobStatus dataclass."""

    def test_job_status_creation(self) -> None:
        """Test JobStatus creation with all fields."""
        status = JobStatus(
            status="SUCCESS",
            build_number=42,
            duration_ms=1234,
            url="https://jenkins.example.com/job/test/42",
        )

        assert status.status == "SUCCESS"
        assert status.build_number == 42
        assert status.duration_ms == 1234
        assert status.url == "https://jenkins.example.com/job/test/42"

    def test_job_status_creation_with_none(self) -> None:
        """Test JobStatus creation with Optional fields as None."""
        status = JobStatus(
            status="queued", build_number=None, duration_ms=None, url=None
        )

        assert status.status == "queued"
        assert status.build_number is None
        assert status.duration_ms is None
        assert status.url is None

    def test_job_status_str_queued(self) -> None:
        """Test __str__() for queued job."""
        status = JobStatus(
            status="queued", build_number=None, duration_ms=None, url=None
        )

        assert str(status) == "Job queued"

    def test_job_status_str_running(self) -> None:
        """Test __str__() for running job."""
        status = JobStatus(
            status="running",
            build_number=42,
            duration_ms=None,
            url="https://jenkins.example.com/job/test/42",
        )

        assert str(status) == "Job #42: running"

    def test_job_status_str_completed(self) -> None:
        """Test __str__() for completed job with duration."""
        status = JobStatus(
            status="SUCCESS",
            build_number=42,
            duration_ms=1234,
            url="https://jenkins.example.com/job/test/42",
        )

        assert str(status) == "Job #42: SUCCESS (1234ms)"

    def test_job_status_str_completed_no_duration(self) -> None:
        """Test __str__() for completed job without duration."""
        status = JobStatus(
            status="SUCCESS",
            build_number=42,
            duration_ms=None,
            url="https://jenkins.example.com/job/test/42",
        )

        assert str(status) == "Job #42: SUCCESS"

    def test_job_status_str_without_build_number(self) -> None:
        """Test __str__() when status is not queued but no build number."""
        status = JobStatus(
            status="FAILURE", build_number=None, duration_ms=None, url=None
        )

        assert str(status) == "FAILURE"


class TestExecutorSummary:
    """Tests for ExecutorSummary dataclass."""

    def test_creation(self) -> None:
        """All fields are stored as given."""
        summary = ExecutorSummary(
            busy=2, total=4, queued=1, queued_labels=("r - #5 - implement",)
        )

        assert summary.busy == 2
        assert summary.total == 4
        assert summary.queued == 1
        assert summary.queued_labels == ("r - #5 - implement",)

    def test_default_queued_labels(self) -> None:
        """queued_labels defaults to an empty tuple."""
        assert ExecutorSummary(busy=0, total=0, queued=0).queued_labels == ()

    def test_frozen(self) -> None:
        """Assigning a field raises FrozenInstanceError."""
        summary = ExecutorSummary(busy=0, total=1, queued=0)

        with pytest.raises(dataclasses.FrozenInstanceError):
            summary.busy = 1  # type: ignore[misc]
