"""GitHub target: a local project directory or a GitHub repository URL.

Workflow functions that only talk to GitHub take a ``target`` so the same code
serves a bot run in a checkout (``Path``) and a checkout-free caller such as
the hub (repo URL ``str``).
"""

from pathlib import Path
from typing import TypedDict

from mcp_coder.mcp_workspace_github import RepoIdentifier

__all__ = ["ManagerKwargs", "Target", "manager_kwargs"]

Target = Path | str
"""A project directory (local checkout) or a GitHub repo URL."""


class ManagerKwargs(TypedDict, total=False):
    """Constructor keywords of the GitHub managers (one of the two is set)."""

    project_dir: Path
    repo_url: str


def manager_kwargs(target: Target) -> ManagerKwargs:
    """Return the manager constructor keywords for ``target``.

    Args:
        target: Project directory or GitHub repo URL (HTTPS or SSH).

    Returns:
        ``{"project_dir": target}`` for a ``Path``; otherwise
        ``{"repo_url": <normalised https URL>}``.

    Raises:
        ValueError: If ``target`` is a string that is not a GitHub repo URL.
    """  # noqa: DOC502 - raised by RepoIdentifier.from_repo_url
    if isinstance(target, Path):
        return ManagerKwargs(project_dir=target)
    return ManagerKwargs(repo_url=RepoIdentifier.from_repo_url(target).https_url)
