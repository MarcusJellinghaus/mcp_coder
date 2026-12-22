"""Per-repo settings the repo settings dialog shows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.mcp_workspace_github import IssueData, RepoIdentifier
from mcp_coder.utils.user_config import get_config_values
from mcp_coder.workflow_utils.issue_helpers import get_issue_status

from .actions.repo_extras import open_repo_session_disabled, verify_repo_disabled
from .cycles.bot_config import bot_config_problem
from .model import HubSnapshot, RepoName
from .settings import Settings
from .ui_registry import LAUNCH_BOT_TOOLTIP

RepoSettingKind = Literal["toggle", "readonly", "link", "button", "text", "chores"]

DEFAULT_CHORE_LABEL = "chores"
NO_CHORES = "–"
"""Chores value when the repo is hidden or its issues cannot be read."""


@dataclass(frozen=True)
class ChoreIssue:
    """One open issue of a repo carrying the repo's chore label."""

    number: int
    title: str
    status: str
    """The ignore_status label, else the ``status-*`` label, ``""`` when none."""
    url: str


@dataclass(frozen=True)
class RepoSetting:
    """One repo setting; ``key`` is a ``hub.json`` path and may contain ``{repo}``."""

    id: str
    label: str
    order: int
    kind: RepoSettingKind
    key: str | None
    value: Callable[[RepoName, Settings, HubSnapshot], Any]
    tooltip: str | None = None
    disabled: Callable[[RepoName, Settings], str | None] | None = None
    """Why the setting is disabled for the repo, or ``None`` when enabled."""
    short_label: str | None = None
    """Column header in the Repos table; ``None`` = ``label``."""


def header_label(setting: RepoSetting) -> str:
    """Return the setting's Repos table column header: ``short_label``, else ``label``."""
    return setting.short_label or setting.label


def setting_key(setting: RepoSetting, repo: RepoName) -> str | None:
    """Return the setting's ``hub.json`` path for ``repo``.

    Returns:
        ``key`` with ``{repo}`` filled in; ``None`` for a setting without a key.
    """
    if setting.key is None:
        return None
    return setting.key.replace("{repo}", repo)


def _show_value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> Any:
    """Return ``repos.<repo>.show`` (default ``True``)."""
    del snapshot
    return settings.get(f"repos.{repo}.show")


SHOW = RepoSetting(
    id="show",
    label="Show",
    order=20,
    kind="toggle",
    key="repos.{repo}.show",
    value=_show_value,
    tooltip="Poll this repo and list its issues",
)


def _interactive_value(
    repo: RepoName, settings: Settings, snapshot: HubSnapshot
) -> Any:
    """Return ``repos.<repo>.interactive`` (default ``True``)."""
    del snapshot
    return settings.get(f"repos.{repo}.interactive")


def _auto_merge_value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> str:
    """Return ``"on"`` / ``"off"`` from config.toml ``[coordinator.repos.<repo>] auto_merge``.

    Only a TOML ``true`` counts as on, the same rule as ``RepoRef.auto_merge``.
    """
    del settings, snapshot
    section = f"coordinator.repos.{repo}"
    value = get_config_values([(section, "auto_merge", None)])[(section, "auto_merge")]
    return "on" if value is True else "off"


INTERACTIVE = RepoSetting(
    id="interactive",
    label="Launch interactive",
    order=30,
    kind="toggle",
    key="repos.{repo}.interactive",
    value=_interactive_value,
    tooltip="Start, restart and clean up this repo's interactive sessions",
    short_label="Interactive",
)


def _no_job_path_reason(repo: RepoName, settings: Settings) -> str | None:
    """Return why the bot never runs for ``repo``: no ``executor_job_path``.

    Returns:
        The config problem message when the repo has no ``executor_job_path``
        and ``repos.<repo>.bot`` is not saved as ``true``; else ``None``, also
        for an invalid executor section (that repo stays in the bot set).
    """
    if settings.saved(f"repos.{repo}.bot") is True:
        return None
    problem = bot_config_problem(repo)
    if problem is None or not problem.no_job_path:
        return None
    return problem.message


def _bot_value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> Any:
    """Return ``repos.<repo>.bot`` (default ``True``).

    ``False`` while ``_no_job_path_reason`` is set: the bot never runs for
    that repo, the same rule as ``cycle_repos``.
    """
    del snapshot
    if _no_job_path_reason(repo, settings) is not None:
        return False
    return settings.get(f"repos.{repo}.bot")


def _bot_disabled(repo: RepoName, settings: Settings) -> str | None:
    """Return the disabled reason: only a repo without job path is disabled."""
    return _no_job_path_reason(repo, settings)


LAUNCH_BOT = RepoSetting(
    id="bot",
    label="Launch bot",
    order=40,
    kind="toggle",
    key="repos.{repo}.bot",
    value=_bot_value,
    tooltip=LAUNCH_BOT_TOOLTIP,
    disabled=_bot_disabled,
    short_label="Bot",
)

AUTO_MERGE = RepoSetting(
    id="auto_merge",
    label="auto_merge",
    order=80,
    kind="readonly",
    key=None,
    value=_auto_merge_value,
    tooltip="From config.toml (read-only)",
)


def _repo_identifier(repo: RepoName) -> RepoIdentifier:
    """Return the identifier of the repo's config.toml ``repo_url``.

    Raises:
        ValueError: When ``repo_url`` is missing, not a string or not a GitHub URL.
    """
    section = f"coordinator.repos.{repo}"
    url = get_config_values([(section, "repo_url", None)])[(section, "repo_url")]
    if not isinstance(url, str):
        raise ValueError(f"[{section}] repo_url is not set")
    return RepoIdentifier.from_repo_url(url)


def _github_value(
    repo: RepoName, settings: Settings, snapshot: HubSnapshot
) -> str | None:
    """Return the repo's GitHub URL; ``None`` when ``repo_url`` is unusable."""
    del settings, snapshot
    try:
        return _repo_identifier(repo).https_url
    except Exception:  # pylint: disable=broad-exception-caught
        return None


def _chore_label_value(
    repo: RepoName, settings: Settings, snapshot: HubSnapshot
) -> str:
    """Return ``repo_extras.<repo>.chore_label``; empty or unset = the default.

    The default is passed explicitly: ``Settings`` defaults cover ``repos.*`` only.
    """
    del snapshot
    label = settings.get(f"repo_extras.{repo}.chore_label", DEFAULT_CHORE_LABEL)
    return label or DEFAULT_CHORE_LABEL


def _chores_value(
    repo: RepoName, settings: Settings, snapshot: HubSnapshot
) -> tuple[ChoreIssue, ...] | str:
    """Return the repo's open issues with the chore label, by number; never raises.

    Repo name and label match ignoring case.

    Returns:
        The chore issues; ``NO_CHORES`` when Show is off (no issues are
        polled) or the repo's config is unusable.
    """
    if settings.get(f"repos.{repo}.show") is False:
        return NO_CHORES
    try:
        full_name = _repo_identifier(repo).full_name.casefold()
        label = _chore_label_value(repo, settings, snapshot).casefold()
        catalogue = load_label_catalogue()

        def status_of(issue: IssueData) -> str:
            ignored = catalogue.ignore_status_label(issue["labels"])
            return ignored.name if ignored is not None else get_issue_status(issue)

        items = [
            ChoreIssue(number, issue["title"], status_of(issue), issue["url"])
            for (name, number), issue in snapshot.issues.items()
            if name.casefold() == full_name
            and issue["state"] == "open"
            and label in (on_issue.casefold() for on_issue in issue["labels"])
        ]
    except Exception:  # pylint: disable=broad-exception-caught
        return NO_CHORES
    return tuple(sorted(items, key=lambda item: item.number))


def _no_value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> None:
    """Return nothing: a button has no value."""
    del repo, settings, snapshot


GITHUB_LINK = RepoSetting(
    id="github",
    label="GitHub",
    order=10,
    kind="link",
    key=None,
    value=_github_value,
    tooltip="Open the repo on GitHub",
    short_label="Repo",
)

CHORES = RepoSetting(
    id="chores",
    label="Chore issues",
    order=50,
    kind="chores",
    key=None,
    value=_chores_value,
    tooltip="Open issues with the chore label",
    short_label="Chores",
)

CHORE_LABEL = RepoSetting(
    id="chore_label",
    label="Chore label",
    order=90,
    kind="text",
    key="repo_extras.{repo}.chore_label",
    value=_chore_label_value,
)

# A button's id is the id of the action it triggers.
VERIFY = RepoSetting(
    id="verify_repo",
    label="Verify",
    order=60,
    kind="button",
    key=None,
    value=_no_value,
    tooltip="Run mcp-coder verify in the repo folder",
    disabled=lambda repo, _settings: verify_repo_disabled(repo),
)

OPEN_REPO_SESSION = RepoSetting(
    id="open_repo_session",
    label="Open session",
    order=70,
    kind="button",
    key=None,
    value=_no_value,
    tooltip="Open a session without an issue in the repo folder",
    disabled=lambda repo, _settings: open_repo_session_disabled(repo),
)

REPO_SETTINGS: list[RepoSetting] = [
    GITHUB_LINK,
    SHOW,
    INTERACTIVE,
    LAUNCH_BOT,
    CHORES,
    VERIFY,
    OPEN_REPO_SESSION,
    AUTO_MERGE,
    CHORE_LABEL,
]
"""Repos table columns; the dialog sorts them by ``order``."""
