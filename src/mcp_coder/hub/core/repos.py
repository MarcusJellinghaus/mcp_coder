"""Repo registry: one immutable ``RepoRef`` per configured repo.

Leaf module: imports nothing from ``hub.core``. Every source maps its own
spelling of a repo through the registry; nothing else converts between the
config.toml section name and ``owner/repo``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import NewType

from mcp_coder.mcp_workspace_github import RepoIdentifier
from mcp_coder.utils import user_config
from mcp_coder.utils.user_config import (
    UserConfigError,
    get_config_values,
    load_config,
)

RepoName = NewType("RepoName", str)

_REPO_KEYS = (
    "repo_url",
    "executor_job_path",
    "auto_merge",
    "update_issue_labels",
    "post_issue_comments",
    "local_path",
    "issue_conversation",
)


@dataclass(frozen=True)
class ConfigProblem:
    """Why config.toml could not be loaded, and where.

    ``line`` is 1-based, ``None`` when there is no line to name; ``message``
    shows no file content, as the file holds tokens.
    """

    file: Path
    line: int | None
    message: str


@dataclass(frozen=True)
class RepoRef:
    """One configured repo, as read from its config.toml section."""

    name: RepoName
    full_name: str
    repo_url: str
    executor_job_path: str | None
    order: int
    auto_merge: bool
    update_issue_labels: bool
    post_issue_comments: bool
    local_path: Path | None = None
    issue_conversation: bool = False


@dataclass(frozen=True)
class RepoRegistry:
    """Every configured repo, plus the repos whose section has an error."""

    refs: tuple[RepoRef, ...] = ()
    errors: Mapping[RepoName, str] = field(default_factory=dict)

    def by_name(self, name: str) -> RepoRef | None:
        """Return the repo with this config.toml section name."""
        for ref in self.refs:
            if ref.name == name:
                return ref
        return None

    def by_full_name(self, full_name: str) -> RepoRef | None:
        """Return the repo with this ``owner/repo``, compared casefolded."""
        wanted = full_name.casefold()
        for ref in self.refs:
            if ref.full_name.casefold() == wanted:
                return ref
        return None

    def canonical_key(self, full_name: str, number: int) -> tuple[str, int] | None:
        """Return the issue key in the registry's spelling; ``None`` if unknown."""
        ref = self.by_full_name(full_name)
        if ref is None:
            return None
        return (ref.full_name, number)


def _load_ref(name: str, order: int) -> RepoRef:
    """Read one ``[coordinator.repos.<name>]`` section.

    Returns:
        The repo's ``RepoRef`` at position ``order``.

    Raises:
        ValueError: The section has no ``repo_url``, an unparseable one, or a
            value of the wrong type.
    """
    section = f"coordinator.repos.{name}"
    values = get_config_values([(section, key, None) for key in _REPO_KEYS])
    url = values[(section, "repo_url")]
    if not isinstance(url, str) or not url:
        raise ValueError("repo_url missing")
    job_path = values[(section, "executor_job_path")]
    raw_local = values[(section, "local_path")]
    return RepoRef(
        name=RepoName(name),
        full_name=RepoIdentifier.from_repo_url(url).full_name,
        repo_url=url,
        executor_job_path=job_path if isinstance(job_path, str) and job_path else None,
        order=order,
        auto_merge=values[(section, "auto_merge")] is True,
        update_issue_labels=values[(section, "update_issue_labels")] is not False,
        post_issue_comments=values[(section, "post_issue_comments")] is not False,
        local_path=Path(raw_local)
        if isinstance(raw_local, str) and raw_local
        else None,
        issue_conversation=values[(section, "issue_conversation")] is True,
    )


def load_registry() -> RepoRegistry:
    """Build the registry from the ``[coordinator.repos.*]`` sections, in order.

    A section with an error is listed in ``errors`` and gets no ``RepoRef``;
    the other repos are unaffected.

    Returns:
        The registry; empty when config.toml does not exist.

    Raises:
        ValueError: config.toml cannot be parsed (no section names are known,
            so this is an engine-level error).
    """  # noqa: DOC502 - raised by load_config
    coordinator = load_config().get("coordinator", {})
    repos = coordinator.get("repos", {}) if isinstance(coordinator, dict) else {}
    refs: list[RepoRef] = []
    errors: dict[RepoName, str] = {}
    for order, name in enumerate(repos if isinstance(repos, dict) else {}):
        try:
            refs.append(_load_ref(name, order))
        except ValueError as exc:
            errors[RepoName(name)] = str(exc)
    return RepoRegistry(refs=tuple(refs), errors=errors)


class RegistryLoader:
    """Registry provider re-reading config.toml only when its mtime changed."""

    def __init__(self) -> None:
        self._registry = RepoRegistry()
        self._error: ConfigProblem | None = None
        self._mtime: float | None = None
        self._loaded = False

    def current(self) -> tuple[RepoRegistry, ConfigProblem | None]:
        """Return the registry and the engine-level config error.

        The config path is looked up on every call. An unparseable file keeps
        the previous registry (empty at start) and reports the error.

        Returns:
            ``(registry, error)``; ``error`` is ``None`` when config.toml parsed.
        """
        path = user_config.get_config_file_path()
        mtime = path.stat().st_mtime if path.exists() else None
        if self._loaded and mtime == self._mtime:
            return self._registry, self._error
        try:
            self._registry = load_registry()
            self._error = None
        except UserConfigError as exc:
            self._error = ConfigProblem(exc.path, exc.line, str(exc))
        self._mtime = mtime
        self._loaded = True
        return self._registry, self._error
