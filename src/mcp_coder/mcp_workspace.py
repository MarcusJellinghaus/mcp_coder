"""Wrapper for mcp-workspace gitignore and file access utilities.

Also re-exports the FILE ACCESS / GIT / GITHUB / GITHUB SECURITY section
formatters and checks that ``mcp-coder verify`` shares with
``mcp-workspace verify``, and the cross-process ``file_lock``.
"""

from mcp_workspace.cli.verify_formatting import (
    format_file_access_section,
    format_git_section,
    format_github_section,
    format_github_security_section,
)
from mcp_workspace.file_tools import FileAccessVerification, verify_file_access
from mcp_workspace.file_tools.directory_utils import (
    FileAccess,
    get_file_access,
    is_path_gitignored,
    validate_access_rules,
)

# Private upstream name: the only API that also returns the rejected references.
from mcp_workspace.main import _check_reference_projects
from mcp_workspace.utils.file_lock import FileLockTimeout, file_lock

__all__ = [
    "FileAccess",
    "FileAccessVerification",
    "FileLockTimeout",
    "_check_reference_projects",
    "file_lock",
    "format_file_access_section",
    "format_git_section",
    "format_github_section",
    "format_github_security_section",
    "get_file_access",
    "is_path_gitignored",
    "validate_access_rules",
    "verify_file_access",
]
