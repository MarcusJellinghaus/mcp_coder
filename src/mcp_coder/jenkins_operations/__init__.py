"""Jenkins job automation utilities.

This package provides utilities for interacting with Jenkins servers
to start jobs, check status, and monitor the queue.

Main Components:
    JenkinsClient: Main client for Jenkins operations
    JobStatus: Dataclass for job status information
    ExecutorSummary: Dataclass for executor and queue statistics
    BuildInfo: Dataclass for a single build in a recent-builds listing
    JenkinsError: Exception for all Jenkins operations

Example:
    >>> from mcp_coder.jenkins_operations import JenkinsClient, JobStatus
    >>> client = JenkinsClient("http://jenkins:8080", "user", "token")
    >>> queue_id = client.start_job("my-job", {"PARAM": "value"})
    >>> status = client.get_job_status(queue_id)
    >>> print(status)
    Job #42: running

Configuration:
    See credentials.py for configuration details.
"""

# Client
from .client import JenkinsClient

# Exception
from .client_base import JenkinsError

# Data models
from .models import BuildInfo, ExecutorSummary, JobStatus

__all__ = [
    # Client
    "JenkinsClient",
    # Models
    "BuildInfo",
    "ExecutorSummary",
    "JobStatus",
    # Exception
    "JenkinsError",
]
