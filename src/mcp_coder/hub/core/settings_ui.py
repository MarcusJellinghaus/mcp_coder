"""Per-repo settings the repo settings dialog shows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from .cycles.launch_bot import bot_config_error
from .model import HubSnapshot, RepoName
from .settings import Settings
from .ui_registry import LAUNCH_BOT_TOOLTIP

RepoSettingKind = Literal["toggle", "readonly", "link", "button", "text"]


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
    disabled: Callable[[RepoName], str | None] | None = None
    """Why the setting is disabled for the repo, or ``None`` when enabled."""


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
    order=10,
    kind="toggle",
    key="repos.{repo}.show",
    value=_show_value,
    tooltip="Poll this repo and list its issues",
)


def _bot_value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> Any:
    """Return ``repos.<repo>.bot`` (default ``False``)."""
    del snapshot
    return settings.get(f"repos.{repo}.bot")


LAUNCH_BOT = RepoSetting(
    id="bot",
    label="Launch bot",
    order=30,
    kind="toggle",
    key="repos.{repo}.bot",
    value=_bot_value,
    tooltip=LAUNCH_BOT_TOOLTIP,
    disabled=bot_config_error,
)

REPO_SETTINGS: list[RepoSetting] = [SHOW, LAUNCH_BOT]
