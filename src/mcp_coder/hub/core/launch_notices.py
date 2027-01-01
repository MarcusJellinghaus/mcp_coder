"""Launch notices: settings problems, migrations and repo set changes, logged to the launch log."""

from __future__ import annotations

import logging
from collections.abc import Mapping

from .cycles.base import no_executor_repos
from .cycles.bot_summary import LOGGER_NAME as BOT_LOGGER_NAME
from .cycles.launch_log import LOGGER_NAME
from .repos import ConfigProblem, RepoName, RepoRegistry
from .settings import Settings, SettingsStore

__all__ = ["apply_settings_notices", "log_launch_changes", "log_settings_problem"]

logger = logging.getLogger(LOGGER_NAME)


def log_settings_problem(store: SettingsStore) -> None:
    """Log the settings load problem once, on the launch logger.

    The launch logger reaches both ``hub.log`` and ``hub-launch.log``.
    """
    store.log_load_problem(logger)


def apply_settings_notices(
    store: SettingsStore, registry: RepoRegistry, config_error: ConfigProblem | None
) -> bool:
    """Migrate the launch defaults and log the repos that kept ``false``.

    With ``config_error`` set (config.toml unreadable) no repo names are
    known, so the migration waits for a registry read without one.

    Returns:
        ``True`` when the migration ran (or was not due); ``False`` while
        ``config_error`` holds it back.
    """
    if config_error is not None:
        return False
    names = [ref.name for ref in registry.refs] + list(registry.errors)
    migrated = store.migrate_launch_defaults(names)
    if migrated:
        logger.info(
            "Launch defaults are now on per repo; kept off for: %s",
            ", ".join(migrated),
        )
    return True


def log_launch_changes(
    old: Mapping[str, tuple[RepoName, ...]],
    new: Mapping[str, tuple[RepoName, ...]],
    registry: RepoRegistry,
    settings: Settings,
) -> None:
    """Log one line per launch toggle whose repo set changed.

    A key missing from ``new`` (toggle off, ``--no-launch``, config error)
    logs nothing, so no "no repo enabled" warning hides a config error.
    The bot logs on ``mcp_coder.hub.bot``, interactive on
    ``mcp_coder.hub.launch``; both reach ``hub-launch.log``.
    """
    for toggle, repos in new.items():
        if old.get(toggle) == repos:
            continue
        is_bot = toggle == "bot"
        log = logging.getLogger(BOT_LOGGER_NAME if is_bot else LOGGER_NAME)
        label = "Launch bot" if is_bot else "Launch interactive"
        if not repos:
            log.warning(
                "%s is on but no repo is enabled: tick repos in Settings → Repos…",
                label,
            )
            continue
        line = f"{label}: {', '.join(repos)}"
        if is_bot:
            left_out = no_executor_repos(registry, settings)
            if left_out:
                line += f"; left out (no executor_job_path): {', '.join(left_out)}"
        log.info("%s", line)
