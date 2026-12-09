"""Start the Jenkins integration-test job for a repo and branch (coordinator --dry-run)."""

import logging
from typing import NamedTuple

from ...jenkins_operations.client import JenkinsClient
from ...jenkins_operations.credentials import get_jenkins_credentials
from ...jenkins_operations.executor import build_jenkins_label
from ...utils.repo_config import load_repo_config, validate_repo_config
from .command_templates import TEST_COMMAND_TEMPLATES

logger = logging.getLogger(__name__)


class DryRunJob(NamedTuple):
    """The started test job."""

    job_path: str  # executor job path from the repo config
    queue_id: int  # Jenkins queue id returned by start_job
    url: str | None  # build URL, None if not known yet


def start_test_job(repo_name: str, branch_name: str, log_level: str) -> DryRunJob:
    """Start the executor job with the OS-specific test command.

    Args:
        repo_name: Repository name to test.
        branch_name: Git branch to test.
        log_level: Log level passed to the test command.

    Returns:
        The executor job path, the queue id and the build URL (None if unknown).

    Raises:
        ValueError: If the repo config is missing or invalid.
    """  # noqa: DOC502 - raised by load_repo_config / validate_repo_config
    # Load and validate repository config
    repo_config = load_repo_config(repo_name)
    validate_repo_config(repo_name, repo_config)

    # Type narrowing: validate_repo_config raises if any fields are None
    # Assert to help mypy understand the values are str after validation
    assert isinstance(repo_config["repo_url"], str)  # noqa: S101
    assert isinstance(repo_config["executor_job_path"], str)  # noqa: S101
    assert isinstance(repo_config["github_credentials_id"], str)  # noqa: S101
    validated_config: dict[str, str] = {
        "repo_url": repo_config["repo_url"],
        "executor_job_path": repo_config["executor_job_path"],
        "github_credentials_id": repo_config["github_credentials_id"],
    }

    # Get Jenkins credentials
    server_url, username, api_token = get_jenkins_credentials()

    # Create Jenkins client
    client = JenkinsClient(server_url, username, api_token)

    # Select template based on OS using dictionary mapping
    # executor_os is guaranteed to be non-None and one of {"windows", "linux"} after validation
    assert isinstance(repo_config["executor_os"], str)  # noqa: S101
    executor_os: str = repo_config["executor_os"]
    test_command = TEST_COMMAND_TEMPLATES[executor_os].format(log_level=log_level)

    # Build job parameters
    params = {
        "REPO_URL": validated_config["repo_url"],
        "BRANCH_NAME": branch_name,
        "COMMAND": test_command,  # OS-aware selection
        "GITHUB_CREDENTIALS_ID": validated_config["github_credentials_id"],
        "LABEL": build_jenkins_label(repo_name, branch_name, "test"),
    }

    # Start job (API token in Basic Auth bypasses CSRF)
    queue_id = client.start_job(validated_config["executor_job_path"], params)

    # Try to get job URL (may not be available immediately)
    try:
        status = client.get_job_status(queue_id)
        job_url = status.url
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
        logger.debug(f"Could not get job status: {e}")
        job_url = None

    return DryRunJob(validated_config["executor_job_path"], queue_id, job_url)
