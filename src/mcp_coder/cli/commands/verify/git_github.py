"""GIT, GITHUB and GITHUB SECURITY sections of the verify command."""

from pathlib import Path
from typing import Any

from ....mcp_workspace import (
    format_git_section,
    format_github_section,
    format_github_security_section,
)
from ....utils.verify_render import STATUS_SYMBOLS, SectionBuilder
from .probes import VerifyProbes


def print_git_github_sections(
    project_dir: Path, probes: VerifyProbes, out: SectionBuilder
) -> dict[str, Any]:
    """Print the GIT, GITHUB and GITHUB SECURITY sections.

    Args:
        project_dir: Repository the checks run against.
        probes: Supplies ``verify_git``, ``verify_github`` and
            ``github_security_rows``.
        out: Builder the sections are written through.

    Returns:
        The GitHub result, for the install hints.
    """
    symbols = STATUS_SYMBOLS
    git_result = probes.verify_git(project_dir, actually_sign=True)
    out.section("GIT", format_git_section(git_result, symbols))

    github_result = probes.verify_github(project_dir)
    out.section("GITHUB", format_github_section(github_result, symbols))
    # Exit-neutral: every row carries warning severity
    out.section(
        "GITHUB SECURITY",
        format_github_security_section(
            probes.github_security_rows(project_dir), symbols
        ),
    )
    return github_result
