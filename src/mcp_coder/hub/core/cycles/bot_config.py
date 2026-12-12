"""Whether a repo's ``[coordinator.repos.*]`` executor config can be dispatched."""

from __future__ import annotations

from typing import NamedTuple

from mcp_coder.utils.repo_config import load_repo_config, validate_repo_config

from ..model import RepoName


class BotConfigProblem(NamedTuple):
    """Why a repo's executor config can't be dispatched.

    Attributes:
        no_job_path: ``True`` when ``executor_job_path`` is missing; ``False``
            when it is set but the section fails ``validate_repo_config``, or
            when the section can't be read.
        message: The ``load_repo_config`` / ``validate_repo_config`` message.
    """

    no_job_path: bool
    message: str


def bot_config_problem(repo: RepoName) -> BotConfigProblem | None:
    """Return why the repo can't be dispatched, split by kind.

    A ``ValueError`` from reading the section (e.g. a wrong-typed key) is a
    problem of this repo only, so it never fails the whole bot cycle.

    Args:
        repo: Section name under ``[coordinator.repos]``.

    Returns:
        The problem, or None when the config is usable.
    """
    try:
        config = load_repo_config(repo)
    except ValueError as exc:
        return BotConfigProblem(False, str(exc))
    try:
        validate_repo_config(repo, config)
    except ValueError as exc:
        return BotConfigProblem(not config.get("executor_job_path"), str(exc))
    return None


def bot_config_error(repo: RepoName) -> str | None:
    """Return why the repo can't be dispatched (missing executor settings, invalid config).

    Args:
        repo: Section name under ``[coordinator.repos]``.

    Returns:
        The ``validate_repo_config`` message, or None when the config is usable.
    """
    problem = bot_config_problem(repo)
    return problem.message if problem is not None else None
