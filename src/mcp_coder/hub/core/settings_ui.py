"""Per-repo settings the repo settings dialog shows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from .model import HubSnapshot, RepoName
from .settings import Settings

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


REPO_SETTINGS: list[RepoSetting] = []
