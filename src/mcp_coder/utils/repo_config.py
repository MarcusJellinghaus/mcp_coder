"""Readers of the ``[coordinator.repos.*]`` config sections.

Provides the per-repo section reader (``load_repo_config``), its validation
(``validate_repo_config``), the distinct executor jobs of all repos
(``configured_executor_jobs``), whether any repo section exists
(``has_repo_sections``), per-repo boolean flags (``get_repo_flag``) and
the lookup of a section by section name or ``owner/repo``
(``resolve_repo_section``, returning a ``RepoSection`` or raising
``RepoSectionNotFoundError``; ``resolve_repo_url`` returns only its
``repo_url``). Kept separate from ``user_config`` so that module stays a pure
schema reader, free of the ``mcp_workspace_git`` and ``mcp_workspace_github``
dependencies these readers pull in.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from mcp_coder.mcp_workspace_git import get_repository_identifier
from mcp_coder.mcp_workspace_github import RepoIdentifier

from .user_config import (
    find_repo_section_by_url,
    get_config_file_path,
    get_config_values,
    load_config,
)

logger = logging.getLogger(__name__)

__all__ = [
    "RepoSection",
    "RepoSectionNotFoundError",
    "configured_executor_jobs",
    "get_repo_flag",
    "has_repo_sections",
    "load_repo_config",
    "resolve_repo_section",
    "resolve_repo_url",
    "validate_repo_config",
]


@dataclass(frozen=True)
class RepoSection:
    """A [coordinator.repos.<name>] section, or the cwd repo without one."""

    name: str
    repo_url: str
    executor_job_path: str | None


class RepoSectionNotFoundError(ValueError):
    """No [coordinator.repos.*] section matches a section name or owner/repo."""


def load_repo_config(repo_name: str) -> dict[str, str | bool | int | list[str] | None]:
    """Load repository configuration from config file.

    Args:
        repo_name: Name of repository to load (e.g., "mcp_coder")

    Returns:
        Dictionary with repo_url, executor_job_path, github_credentials_id, executor_os,
        update_issue_labels, post_issue_comments and issue_conversation.
        Values may be None except executor_os which defaults to "linux" (normalized to lowercase),
        update_issue_labels / post_issue_comments, which default to True unless
        the section sets them to false, and issue_conversation, which defaults to
        False unless the section sets it to true.
    """
    section = f"coordinator.repos.{repo_name}"

    # Batch fetch all config values in single disk read
    config = get_config_values(
        [
            (section, "repo_url", None),
            (section, "executor_job_path", None),
            (section, "github_credentials_id", None),
            (section, "executor_os", None),
            (section, "update_issue_labels", None),
            (section, "post_issue_comments", None),
            (section, "issue_conversation", None),
        ]
    )

    repo_url = config[(section, "repo_url")]
    executor_job_path = config[(section, "executor_job_path")]
    github_credentials_id = config[(section, "github_credentials_id")]

    # Load executor_os with default and normalize to lowercase
    raw_executor_os = config[(section, "executor_os")]
    if isinstance(raw_executor_os, str):
        executor_os = raw_executor_os.lower()  # Normalize to lowercase
    else:
        executor_os = "linux"  # Default

    # Always return dict with field values (may be None except executor_os and bool flags)
    return {
        "repo_url": repo_url,
        "executor_job_path": executor_job_path,
        "github_credentials_id": github_credentials_id,
        "executor_os": executor_os,
        "update_issue_labels": config[(section, "update_issue_labels")] is not False,
        "post_issue_comments": config[(section, "post_issue_comments")] is not False,
        "issue_conversation": config[(section, "issue_conversation")] is True,
    }


def validate_repo_config(
    repo_name: str, config: dict[str, str | bool | int | list[str] | None]
) -> dict[str, str]:
    """Validate repository configuration has all required fields.

    Args:
        repo_name: Name of repository being validated
        config: Repository configuration dict with possibly None values

    Returns:
        repo_url, executor_job_path, github_credentials_id and executor_os.

    Raises:
        ValueError: If any required fields are missing or invalid with detailed error message
    """
    required_fields = ["repo_url", "executor_job_path", "github_credentials_id"]
    missing_fields = []

    for field in required_fields:
        if field not in config or not config[field]:
            missing_fields.append(field)

    if missing_fields:
        config_path = get_config_file_path()
        section_name = f"coordinator.repos.{repo_name}"

        # Build concise one-line error message for each missing field
        if len(missing_fields) == 1:
            field = missing_fields[0]
            error_msg = (
                f"Config file: {config_path} - "
                f"section [{section_name}] - "
                f"value for field '{field}' missing"
            )
        else:
            # Multiple missing fields
            fields_str = "', '".join(missing_fields)
            error_msg = (
                f"Config file: {config_path} - "
                f"section [{section_name}] - "
                f"values for fields '{fields_str}' missing"
            )

        raise ValueError(error_msg)

    # Validate executor_os field (already normalized to lowercase by load_repo_config)
    executor_os = config.get("executor_os", "linux")
    if executor_os not in ["windows", "linux"]:
        config_path = get_config_file_path()
        section_name = f"coordinator.repos.{repo_name}"
        error_msg = (
            f"Config file: {config_path} - "
            f"section [{section_name}] - "
            f"value for field 'executor_os' invalid: got '{executor_os}'. "
            f"Must be 'windows' or 'linux' (case-insensitive)"
        )
        raise ValueError(error_msg)

    # The config reader rejects non-string values, so str() only narrows the type
    return {field: str(config[field]) for field in required_fields} | {
        "executor_os": str(executor_os)
    }


def configured_executor_jobs() -> list[str]:
    """Return the distinct executor_job_path values of all coordinator repos.

    Returns:
        Sorted distinct non-blank job paths; [] when none are configured.
    """
    repos = load_config().get("coordinator", {}).get("repos", {})
    if not isinstance(repos, dict):
        return []
    paths = {r.get("executor_job_path") for r in repos.values() if isinstance(r, dict)}
    return sorted(p for p in paths if isinstance(p, str) and p.strip())


def has_repo_sections() -> bool:
    """Return True when [coordinator.repos] has at least one entry.

    Any entry counts, also one without a usable repo_url. Errors loading the
    config propagate as ValueError.
    """
    repos = load_config().get("coordinator", {}).get("repos", {})
    return isinstance(repos, dict) and bool(repos)


def resolve_repo_section(value: str) -> RepoSection:
    """Resolve a section name or ``owner/repo`` to its coordinator section.

    A value without ``/`` is matched exactly (case-sensitive) against the
    ``[coordinator.repos.<name>]`` section names. A value with ``/`` is matched
    case-insensitively against the ``owner/repo`` parsed from each section's
    ``repo_url``. Sections without a usable ``repo_url`` are skipped.

    Args:
        value: Section name, or ``owner/repo``.

    Returns:
        The matching section: its name, its ``repo_url`` exactly as written in
        the config, and its ``executor_job_path`` (``None`` when missing,
        blank or not a string).

    Raises:
        RepoSectionNotFoundError: No section matches; message starts with
            "No coordinator section matches --repo '<value>'" and lists the
            configured sections. A ``ValueError`` subclass, so callers of
            ``resolve_repo_url`` keep working unchanged. Errors loading the
            config stay plain ``ValueError``s.
    """
    repos = load_config().get("coordinator", {}).get("repos", {})
    if not isinstance(repos, dict):
        repos = {}
    by_full_name = "/" in value
    for name, section in repos.items():
        url = section.get("repo_url") if isinstance(section, dict) else None
        if not isinstance(url, str) or not url:
            continue
        if not by_full_name:
            if name != value:
                continue
        else:
            try:
                full_name = RepoIdentifier.from_repo_url(url).full_name
            except ValueError:
                continue
            if full_name.casefold() != value.casefold():
                continue
        job = section.get("executor_job_path")
        return RepoSection(
            name=name,
            repo_url=url,
            executor_job_path=job if isinstance(job, str) and job.strip() else None,
        )
    # The "No coordinator section matches --repo" prefix is matched by /epic_run.
    raise RepoSectionNotFoundError(
        f"No coordinator section matches --repo '{value}' "
        f"(configured sections: {', '.join(repos) or 'none'})"
    )


def resolve_repo_url(value: str) -> str:
    """Resolve a coordinator section name or ``owner/repo`` to the section's repo_url.

    Matching and errors follow ``resolve_repo_section``: no match raises
    ``RepoSectionNotFoundError`` (a ``ValueError``) listing the configured
    sections.

    Args:
        value: Section name, or ``owner/repo``.

    Returns:
        The matching section's ``repo_url``, exactly as written in the config.
    """
    return resolve_repo_section(value).repo_url


def get_repo_flag(project_dir: Path, key: str, default: bool = False) -> bool:
    """Resolve a boolean [coordinator.repos.*] flag for a project's git remote.

    Maps project_dir -> git remote https URL -> matching repo config section ->
    typed bool flag value. Returns ``default`` when the repo has no remote, no
    matching section, or the flag is unset / non-boolean.

    Args:
        project_dir: Project directory for git remote URL detection.
        key: Flag key within the repo config section.
        default: Value returned when the flag cannot be resolved.

    Returns:
        The resolved boolean flag value, or ``default``.
    """
    identifier = get_repository_identifier(project_dir)
    repo_url = identifier.https_url if identifier else None
    if not repo_url:
        logger.debug("No git remote for %s; using default %s", project_dir, default)
        return default

    section = find_repo_section_by_url(repo_url)
    if not section:
        logger.debug("No config section for %s; using default %s", repo_url, default)
        return default

    value = get_config_values([(section, key, None)])[(section, key)]
    return value if isinstance(value, bool) else default
