"""Jenkins API client.

Responsibility:
    Talking to Jenkins: start jobs, job status, queue and executor state,
    build listings. Independent of git and GitHub.

Not here:
    - command-line front-ends → `jenkins_tools`
    - deciding what to dispatch → `workflows.coordinator`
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
