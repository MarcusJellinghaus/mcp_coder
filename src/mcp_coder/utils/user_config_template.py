"""Default user config file (config.toml) writer.

Creates ~/.mcp_coder/config.toml from a commented template on first use.
"""

from .log_utils import log_function_call
from .user_config import get_config_file_path


@log_function_call
def create_default_config() -> bool:
    r"""Create default configuration file with template content.

    Creates ~/.mcp_coder/config.toml with example configuration
    including Jenkins settings and repository examples.

    Returns:
        True if config was created, False if it already exists
    """
    config_path = get_config_file_path()

    # Don't overwrite existing config
    if config_path.exists():
        return False

    # Create parent directory
    config_path.parent.mkdir(parents=True, exist_ok=True)

    # Define template content
    template = """# MCP Coder Configuration
# Update with your actual credentials and repository information

# [llm]
# Default LLM provider: "claude" (default), "copilot", or "langchain"
# default_provider = "copilot"

# [mcp]
# Default MCP config file path (relative to --project-dir or absolute)
# Leave unset to use the file for your system (.mcp.macos.json / .mcp.linux.json, else .mcp.json)
# Environment variable (higher priority): MCP_CODER_MCP_CONFIG
# default_config_path = ".mcp.json"

[github]
# GitHub authentication
# Environment variable (higher priority): GITHUB_TOKEN
token = "ghp_your_github_personal_access_token_here"
# Extra logins whose PR/issue comments are trusted, besides repo
# owners, members and collaborators (e.g. a CI machine user)
# List GitHub App bots as "<slug>[bot]"; a bare name trusts a user account
# List bots that open PRs (e.g. "dependabot[bot]") so the hub assesses them
# Also decides issue-body trust and bot dispatch, not only PR display
# trusted_commenters = ["your-ci-user"]
# GitHub traffic log (read by mcp-workspace; opt-in, only `true` enables it)
# traffic_log = true
# traffic_log_dir = "~/.mcp_coder/logs/github_traffic"

[jenkins]
# Jenkins server configuration
# Environment variables (higher priority): JENKINS_URL, JENKINS_USER, JENKINS_TOKEN
server_url = "https://jenkins.example.com:8080"
username = "your-jenkins-username"
api_token = "your-jenkins-api-token"
test_job = "Tests/mcp-coder-simple-test"  # Job for integration tests
test_job_coordination = "Tests/mcp-coder-coordinator-test"  # Job for coordinator tests

# Coordinator test repositories
# Add your repositories here following this pattern

[coordinator.repos.mcp_coder]
repo_url = "https://github.com/your-org/mcp_coder.git"
executor_job_path = "Tests/mcp-coder-coordinator-test"
github_credentials_id = "github-general-pat"
# executor_os: "windows" or "linux" (default: "linux", case-insensitive)
# Use "windows" for Windows Jenkins executors, "linux" for Linux/container executors
executor_os = "linux"
update_issue_labels = true
post_issue_comments = true
# Optional, default: false; read where the workflows run (the Jenkins executor):
# auto_review_plan = true  # a bot reviews the plan (status-14)
# auto_review_implementation = true  # a bot reviews the implementation (status-17)
# auto_merge = true  # squash-merge the PR once CI passes on its HEAD
# Optional, default: false; read where the coordinator or hub and define-labels run.
# If those are different machines, set it in both config files:
# issue_conversation = true  # /analyse and /analyse_auto GitHub commands

[coordinator.repos.mcp_workspace]
repo_url = "https://github.com/your-org/mcp-workspace.git"
executor_job_path = "Tests/mcp-workspace-coordinator-test"
github_credentials_id = "github-general-pat"
executor_os = "linux"
update_issue_labels = true
post_issue_comments = true

# Example Windows executor configuration:
# [coordinator.repos.windows_project]
# repo_url = "https://github.com/your-org/windows-app.git"
# executor_job_path = "Windows/Executor/Test"
# github_credentials_id = "github-general-pat"
# executor_os = "windows"
# update_issue_labels = true
# post_issue_comments = true

# Add more repositories as needed:
# [coordinator.repos.your_repo_name]
# repo_url = "https://github.com/your-org/your_repo.git"
# executor_job_path = "Tests/your-repo-coordinator-test"
# github_credentials_id = "github-credentials-id"
# executor_os = "linux"
# local_path = "C:/path/to/your/clone"  # hub: open-only folder for "Open session"

[vscodeclaude]
# VSCodeClaude session configuration
# workspace_base = "C:/path/to/vscodeclaude/workspaces"
# max_sessions = 3
# extra_mcp_config = "~/.claude.json"  # interactive sessions only; extra MCP servers
"""

    # Write template to file
    config_path.write_text(template, encoding="utf-8")

    return True
