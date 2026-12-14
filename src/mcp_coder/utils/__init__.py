"""Technical helpers and shims for shared libraries.

Responsibility:
    Technical helpers and the shims to shared libraries: subprocess, logging,
    user config, toolkit contract, user app data, fs (line endings, path
    containment).

Not here:
    - git / GitHub operations → `mcp_workspace_git` / `mcp_workspace_github`
    - workflow helpers → `workflow_utils`
    - config data → `config`

Note: Import order is critical to prevent circular imports.
      Layer 1 (core utilities without internal dependencies) comes before
      Layer 2 (operations that depend on Layer 1). Import sorting is
      disabled for this file - do not reorder imports.
"""

# isort: skip_file

# Layer 1: Core utilities (no dependencies on other utils submodules)
from .log_utils import OUTPUT, log_function_call, setup_logging
from .subprocess_runner import (
    CommandOptions,
    CommandResult,
    execute_command,
    execute_subprocess,
)
from .user_config import get_config_file_path, get_config_values
from .user_config_template import create_default_config
from .mlflow_config_loader import load_mlflow_config
from .folder_deletion import DeletionFailureReason, DeletionResult, safe_delete_folder

from ..mcp_workspace_github import PullRequestManager

__all__ = [
    # Logging utilities
    "OUTPUT",
    "log_function_call",
    "setup_logging",
    # User configuration
    "create_default_config",
    "get_config_file_path",
    "get_config_values",
    # MLflow configuration loader
    "load_mlflow_config",
    # Subprocess operations
    "CommandOptions",
    "CommandResult",
    "execute_command",
    "execute_subprocess",
    # GitHub operations
    "PullRequestManager",
    # Folder deletion
    "DeletionFailureReason",
    "DeletionResult",
    "safe_delete_folder",
]
