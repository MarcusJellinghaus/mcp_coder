"""Verify command for the MCP Coder CLI.

``_run_verify`` is a top-to-bottom script of section calls; each section
lives in its own module of this package. The exit code comes from the rows
the sections print.
"""

import argparse
import datetime
import logging
import os
from pathlib import Path

from ....llm.claude_settings import scan_claude_settings_env
from ....utils.verify_render import STATUS_SYMBOLS, SectionBuilder
from ...shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)
from .claude import print_claude_section
from .config import print_config_section
from .coordinator_section import print_coordinator_section
from .environment import _print_environment_section
from .file_access import _print_file_access_section
from .formatting import RecordingSectionBuilder
from .git_github import print_git_github_sections
from .install_hints import print_install_instructions
from .jenkins import print_jenkins_sections
from .llm_provider import print_llm_provider_sections
from .llm_test import print_llm_test_section
from .mcp import print_mcp_sections
from .mlflow_section import print_mlflow_section
from .probes import VerifyProbes, real_probes
from .project import _print_project_section
from .prompts import print_prompts_section

logger = logging.getLogger(__name__)


def configure_verify(parser: argparse.ArgumentParser) -> None:
    """Add the verify command's arguments."""
    parser.add_argument(
        "--check-models",
        action="store_true",
        help="List available models for the configured LangChain backend (requires network)",
    )
    add_project_dir_arg(parser)
    add_llm_method_arg(parser)
    add_mcp_config_arg(
        parser, help="Path to the MCP config file for MCP agent smoke test"
    )
    add_settings_arg(parser)
    parser.add_argument(
        "--list-mcp-tools",
        action="store_true",
        help="List MCP tools with descriptions grouped by server",
    )


def execute_verify(args: argparse.Namespace) -> int:
    """Execute verify command: orchestrate domain checks and format output.

    The registry handler; it takes only ``args``, like every handler.

    Args:
        args: Command line arguments (expects args.check_models: bool)

    Returns:
        Exit code: 1 when any ``[ERR]`` row was printed, else 0.
    """
    return _execute_with_probes(args, real_probes())


def _execute_with_probes(args: argparse.Namespace, probes: VerifyProbes) -> int:
    """Run verify on *probes* and return the exit code of the printed rows.

    Args:
        args: Command line arguments, as for ``execute_verify``.
        probes: The domain calls to make.

    Returns:
        Exit code: 1 when any ``[ERR]`` row was printed, else 0.
    """
    # Not ``with RecordingSectionBuilder() as out``: SectionBuilder.__enter__
    # is typed to return SectionBuilder, which has no ``exit_code``.
    out = RecordingSectionBuilder()
    with out:
        _run_verify(args, out, probes)
    logger.info("Verify command completed with exit code %d", out.exit_code)
    return out.exit_code


def _run_verify(
    args: argparse.Namespace, out: SectionBuilder, probes: VerifyProbes
) -> None:
    """Body of execute_verify; writes sections through *out*.

    Args:
        args: Command line arguments, as for ``execute_verify``.
        out: Builder every section is written through; the exit code comes
            from the rows it records.
        probes: The domain calls (network, subprocess, home config).
    """
    logger.info("Executing verify command")
    _print_environment_section(out, package_version=probes.package_version)
    project_dir = Path(args.project_dir).resolve() if args.project_dir else Path.cwd()
    print_config_section(probes, out, project_dir)

    active_provider, source = probes.resolve_llm_method(args.llm_method)
    print_prompts_section(project_dir, active_provider, probes, out)

    # Claude settings are scanned for guarded env overrides; the --settings
    # file only reaches the Claude provider.
    settings_file = probes.resolve_claude_settings_path(
        args.settings, project_dir=args.project_dir
    )
    claude_env = scan_claude_settings_env(
        project_dir,
        settings_file=settings_file if active_provider == "claude" else None,
        env=os.environ,
    )
    _print_project_section(
        project_dir,
        STATUS_SYMBOLS,
        out,
        claude_env,
        verify_toolkit=probes.verify_toolkit,
        diagnose_setup=probes.diagnose_setup,
    )
    # Every Claude call would raise on an override, so LLM TEST is skipped
    claude_env_blocked = active_provider == "claude" and bool(claude_env[0])

    # Resolved for ALL providers: FILE ACCESS reads the reference projects
    # from it, and the provider and MCP checks below reuse it.
    mcp_config = probes.resolve_mcp_config_path(
        args.mcp_config, project_dir=args.project_dir
    )
    # MCP_CODER_* env vars resolve ${...} placeholders in .mcp.json for FILE
    # ACCESS, the MCP health checks and LLM TEST.
    env_vars = probes.prepare_llm_environment(project_dir)
    references = _print_file_access_section(
        project_dir,
        mcp_config,
        env_vars,
        STATUS_SYMBOLS,
        out,
        verify_file_access=probes.verify_file_access,
        lookup=probes.lookup_reference_projects,
    )

    github_result = print_git_github_sections(project_dir, probes, out)
    print_coordinator_section(project_dir, references, probes, out)
    print_jenkins_sections(probes, out)
    claude_result = print_claude_section(active_provider, probes, out)
    langchain_result = print_llm_provider_sections(
        args, active_provider, source, mcp_config, probes, out
    )
    mcp_config_ok = print_mcp_sections(
        args, project_dir, active_provider, mcp_config, env_vars, probes, out
    )

    # LLM TEST is skipped on a malformed .mcp.json and on a Claude settings
    # override (MCP CONFIG and PROJECT report them); MLflow still gets since=.
    if mcp_config_ok is not False and not claude_env_blocked:
        since = print_llm_test_section(
            project_dir,
            active_provider,
            mcp_config,
            env_vars,
            settings_file,
            probes,
            out,
        )
    else:
        since = datetime.datetime.now(datetime.UTC)

    print_mlflow_section(since, probes, out)
    print_install_instructions(
        [r for r in (github_result, langchain_result, claude_result) if r], out
    )
