"""Launch notices: settings problems and migrations, logged to the launch log."""

from __future__ import annotations

import logging

from .cycles.launch_log import LOGGER_NAME
from .repos import RepoRegistry
from .settings import SettingsStore

__all__ = ["apply_settings_notices", "log_settings_problem"]

logger = logging.getLogger(LOGGER_NAME)


def log_settings_problem(store: SettingsStore) -> None:
    """Log the settings load problem once, on the launch logger.

    The launch logger reaches both ``hub.log`` and ``hub-launch.log``.
    """
    store.log_load_problem(logger)


def apply_settings_notices(
    store: SettingsStore, registry: RepoRegistry, config_error: str | None
) -> None:
    """Migrate the launch defaults and log the repos that kept ``false``.

    With ``config_error`` set (config.toml unreadable) no repo names are
    known, so the migration waits for a start with a readable config.toml.
    """
    if config_error is not None:
        return
    names = [ref.name for ref in registry.refs] + list(registry.errors)
    migrated = store.migrate_launch_defaults(names)
    if migrated:
        logger.info(
            "Launch defaults are now on per repo; kept off for: %s",
            ", ".join(migrated),
        )
