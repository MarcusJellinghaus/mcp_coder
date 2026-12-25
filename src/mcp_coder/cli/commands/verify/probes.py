"""Domain calls of the verify command, injected as one object.

``VerifyProbes`` holds every call that reaches the network, a subprocess or
the home-directory config. ``real_probes`` builds the real ones; tests pass
fakes instead of patching module globals.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from importlib.metadata import version
from pathlib import Path
from typing import Any

from ....install.setup_state import SetupProblem, SetupState, diagnose_setup
from ....jenkins_operations.verify_jenkins import verify_jenkins
from ....llm.env import prepare_llm_environment
from ....llm.interface import prompt_llm
from ....llm.mlflow_verify import verify_mlflow
from ....llm.providers.claude.claude_cli_verification import verify_claude
from ....llm.providers.claude.claude_executable_finder import find_claude_executable
from ....mcp_workspace import FileAccessVerification, verify_file_access
from ....mcp_workspace_git import get_repository_identifier, verify_git
from ....mcp_workspace_github import (
    RepoIdentifier,
    github_security_rows,
    verify_github,
)
from ....utils.mcp_verification import ClaudeMCPStatus, parse_claude_mcp_list
from ....utils.repo_config import (
    RepoSection,
    get_repo_flag,
    has_repo_sections,
    resolve_repo_section,
)
from ....utils.setup_config import SetupConfig
from ....utils.toolkit import VerifyItem
from ....utils.toolkit_runner import verify_toolkit
from ....utils.user_config import verify_config
from ....utils.verify_render import Row
from ...utils import (
    find_context_claude_md,
    resolve_claude_settings_path,
    resolve_llm_method,
    resolve_mcp_config_path,
)
from .file_access import AcceptedReference, _lookup_reference_projects
from .mcp_edit_smoke import _run_mcp_edit_smoke_test


@dataclass(frozen=True)
class VerifyProbes:
    """The domain calls the verify script makes, one field per call."""

    verify_config: Callable[[], dict[str, Any]]
    verify_git: Callable[..., dict[str, Any]]
    verify_github: Callable[[Path], dict[str, Any]]
    github_security_rows: Callable[[Path], dict[str, Any]]
    verify_jenkins: Callable[[], tuple[dict[str, Any], dict[str, Any]]]
    verify_claude: Callable[[], dict[str, Any]]
    find_claude_executable: Callable[..., str | None]
    parse_claude_mcp_list: Callable[..., list[ClaudeMCPStatus] | None]
    verify_langchain: Callable[..., dict[str, Any]]
    verify_mcp_servers: Callable[..., dict[str, Any]]
    load_langchain_config: Callable[[], dict[str, Any]]
    prompt_llm: Callable[..., Any]
    mcp_edit_smoke: Callable[..., Row]
    verify_mlflow: Callable[..., dict[str, Any]]
    verify_toolkit: Callable[..., list[VerifyItem]]
    diagnose_setup: Callable[
        [Path, SetupConfig], tuple[list[SetupProblem], SetupState | None]
    ]
    resolve_llm_method: Callable[..., tuple[str, str]]
    resolve_mcp_config_path: Callable[..., str | None]
    resolve_claude_settings_path: Callable[..., str | None]
    prepare_llm_environment: Callable[[Path], dict[str, str]]
    verify_file_access: Callable[[Path], FileAccessVerification]
    lookup_reference_projects: Callable[
        ..., tuple[list[AcceptedReference], list[tuple[str, str]]]
    ]
    find_context_claude_md: Callable[[Path], list[Path]]
    package_version: Callable[[str], str]
    issue_conversation: Callable[[Path], bool]
    repository_identifier: Callable[[Path], RepoIdentifier | None]
    has_repo_sections: Callable[[], bool]
    resolve_repo_section: Callable[[str], RepoSection]


def _verify_langchain(**kwargs: Any) -> dict[str, Any]:
    """Run ``verify_langchain``; imported on call (provider loading).

    Returns:
        The LangChain verification result.
    """
    from ....llm.providers.langchain.verification import (  # noqa: PLC0415  # provider loading
        verify_langchain,
    )

    return verify_langchain(**kwargs)


def _verify_mcp_servers(
    mcp_config_path: str, env_vars: dict[str, str] | None
) -> dict[str, Any]:
    """Run ``verify_mcp_servers``; raises ImportError without the LangChain extras.

    Returns:
        The MCP server health result.
    """
    from ....llm.providers.langchain.verification import (  # noqa: PLC0415  # provider loading
        verify_mcp_servers,
    )

    return verify_mcp_servers(mcp_config_path, env_vars=env_vars)


def _load_langchain_config() -> dict[str, Any]:
    """Read the ``[llm.langchain]`` config; imported on call (provider loading).

    Returns:
        The LangChain config values.
    """
    from ....llm.providers.langchain._config_source import (  # noqa: PLC0415  # provider loading
        _load_langchain_config as load,
    )

    return load()


def real_probes() -> VerifyProbes:
    """Build the probes that call the real domain functions.

    Returns:
        Probes calling the real domain functions; none is called here.
    """
    return VerifyProbes(
        verify_config=verify_config,
        verify_git=verify_git,
        verify_github=verify_github,
        github_security_rows=github_security_rows,
        verify_jenkins=verify_jenkins,
        verify_claude=verify_claude,
        find_claude_executable=find_claude_executable,
        parse_claude_mcp_list=parse_claude_mcp_list,
        verify_langchain=_verify_langchain,
        verify_mcp_servers=_verify_mcp_servers,
        load_langchain_config=_load_langchain_config,
        prompt_llm=prompt_llm,
        mcp_edit_smoke=partial(_run_mcp_edit_smoke_test, prompt_llm=prompt_llm),
        verify_mlflow=verify_mlflow,
        verify_toolkit=verify_toolkit,
        diagnose_setup=diagnose_setup,
        resolve_llm_method=resolve_llm_method,
        resolve_mcp_config_path=resolve_mcp_config_path,
        resolve_claude_settings_path=resolve_claude_settings_path,
        prepare_llm_environment=prepare_llm_environment,
        verify_file_access=verify_file_access,
        lookup_reference_projects=_lookup_reference_projects,
        find_context_claude_md=find_context_claude_md,
        package_version=version,
        issue_conversation=partial(get_repo_flag, key="issue_conversation"),
        repository_identifier=get_repository_identifier,
        has_repo_sections=has_repo_sections,
        resolve_repo_section=resolve_repo_section,
    )
