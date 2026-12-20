"""MCP Coder - An AI-powered software development automation toolkit.

This package provides extensible LLM interfaces for code analysis, testing, and implementation
workflows. It supports multiple LLM providers.

Main Interfaces:
    prompt_llm: High-level interface returning full LLMResponseDict with session management

Example:
    >>> from mcp_coder import prompt_llm
    >>> result = prompt_llm("Explain recursion", project_dir=".", provider="claude")
    >>> print(result["text"])
"""

# Fail cleanly (not with a cryptic traceback) when a mandatory dependency is
# missing — e.g. a `pip install --no-deps` install. This guard MUST run before
# any submodule import (the TYPE_CHECKING block and the lazy `__getattr__`
# below), which is why it is the first statement after the docstring.
# Fail-open: any unexpected internal error is swallowed so a healthy install
# is never broken (SystemExit subclasses BaseException, so the intended clean
# exit-1 still propagates). See mcp_coder/_depcheck.py.
try:
    from . import _depcheck

    _depcheck.ensure_dependencies()
except Exception:  # noqa: BLE001, S110 — fail-open: never break a healthy install
    pass

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .checks.branch_status import collect_branch_status
    from .llm.interface import prompt_llm
    from .llm.mlflow_verify import verify_mlflow
    from .llm.providers.claude.claude_cli_verification import verify_claude
    from .llm.providers.claude.claude_executable_finder import (
        find_claude_executable,
        verify_claude_installation,
    )
    from .llm.providers.langchain.verification import verify_langchain
    from .llm.serialization import deserialize_llm_response, serialize_llm_response
    from .llm.types import LLM_RESPONSE_VERSION, LLMResponseDict
    from .mcp_workspace_git import (
        CommitResult,
        commit_all_changes,
        commit_staged_files,
        get_full_status,
        git_push,
        is_git_repository,
    )
    from .mcp_workspace_github import CommentData, IssueData, IssueManager, LabelData
    from .prompt_manager import (
        get_prompt,
        validate_prompt_directory,
        validate_prompt_markdown,
    )
    from .utils.subprocess_runner import (
        CommandOptions,
        CommandResult,
        execute_command,
        execute_subprocess,
    )
    from .workflow_utils.commit_operations import generate_commit_message_with_llm

# Version is automatically determined from git tags via setuptools-scm
try:
    from importlib.metadata import version

    __version__ = version("mcp-coder")
except Exception:  # pylint: disable=broad-exception-caught  # optional import fallback — broad catch intentional
    # Fallback for development/editable installs without proper metadata
    __version__ = "0.0.0.dev0+unknown"

__all__ = [
    # Core LLM interfaces
    "prompt_llm",
    "serialize_llm_response",
    "deserialize_llm_response",
    # LLM Types
    "LLMResponseDict",
    "LLM_RESPONSE_VERSION",
    # Claude executable utilities
    "find_claude_executable",
    "verify_claude_installation",
    # Command execution
    "execute_command",
    "execute_subprocess",
    "CommandResult",
    "CommandOptions",
    # Git operations - Public API
    "CommitResult",
    "commit_all_changes",
    "commit_staged_files",
    "get_full_status",
    "git_push",
    "is_git_repository",
    # GitHub operations - Public API
    "IssueManager",
    "IssueData",
    "CommentData",
    "LabelData",
    # Prompt management
    "get_prompt",
    "validate_prompt_markdown",
    "validate_prompt_directory",
    # Verification functions
    "verify_claude",
    "verify_langchain",
    "verify_mlflow",
    # Commit operations
    "generate_commit_message_with_llm",
    # Branch status
    "collect_branch_status",
]

# Public name -> module (relative to this package) that defines it. Resolved
# on first access by __getattr__, so importing mcp_coder loads none of them.
_LAZY_IMPORTS: dict[str, str] = {
    "prompt_llm": ".llm.interface",
    "serialize_llm_response": ".llm.serialization",
    "deserialize_llm_response": ".llm.serialization",
    "LLMResponseDict": ".llm.types",
    "LLM_RESPONSE_VERSION": ".llm.types",
    "find_claude_executable": ".llm.providers.claude.claude_executable_finder",
    "verify_claude_installation": ".llm.providers.claude.claude_executable_finder",
    "execute_command": ".utils.subprocess_runner",
    "execute_subprocess": ".utils.subprocess_runner",
    "CommandResult": ".utils.subprocess_runner",
    "CommandOptions": ".utils.subprocess_runner",
    "CommitResult": ".mcp_workspace_git",
    "commit_all_changes": ".mcp_workspace_git",
    "commit_staged_files": ".mcp_workspace_git",
    "get_full_status": ".mcp_workspace_git",
    "git_push": ".mcp_workspace_git",
    "is_git_repository": ".mcp_workspace_git",
    "IssueManager": ".mcp_workspace_github",
    "IssueData": ".mcp_workspace_github",
    "CommentData": ".mcp_workspace_github",
    "LabelData": ".mcp_workspace_github",
    "get_prompt": ".prompt_manager",
    "validate_prompt_markdown": ".prompt_manager",
    "validate_prompt_directory": ".prompt_manager",
    "verify_claude": ".llm.providers.claude.claude_cli_verification",
    "verify_langchain": ".llm.providers.langchain.verification",
    "verify_mlflow": ".llm.mlflow_verify",
    "generate_commit_message_with_llm": ".workflow_utils.commit_operations",
    "collect_branch_status": ".checks.branch_status",
}


def __getattr__(name: str) -> Any:
    """Resolve a public name on first access.

    Keeps ``import mcp_coder`` from loading the LLM, LangChain and
    branch-status stacks at startup. The resolved value is cached in the
    module globals, so later lookups bypass this function.

    Returns:
        The requested attribute from the module listed in ``_LAZY_IMPORTS``.

    Raises:
        AttributeError: If the attribute is not a lazily exported name.
    """
    module = _LAZY_IMPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(module, __name__), name)
    globals()[name] = value
    return value
