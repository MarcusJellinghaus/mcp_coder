"""Engine factory: wires the registries into a ``HubEngine`` (D-24).

The registry lists are read as module attributes at call time, so a test can
monkeypatch them before building an engine.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import (
    actions,
    assess,
    columns,
    cycles,
    footer,
    groups,
    links,
    log_handlers,
    rows,
    sources,
)
from . import view_modes as view_modes_module
from .engine import HubEngine, RegistryProvider
from .model import HubSnapshot
from .options import HubOptions
from .rate_budget import BudgetIntervalPolicy
from .repos import RegistryLoader
from .settings import SettingsStore, default_settings_path


def build_engine(
    options: HubOptions,
    on_snapshot: Callable[[HubSnapshot], None],
    *,
    settings_path: Path | None = None,
    registry_provider: RegistryProvider | None = None,
) -> HubEngine:
    """Build an engine from the registered sources, cycles and stages.

    Returns:
        The engine, not started; ``hub.json`` is loaded from ``settings_path``
        (default: the user's ``hub.json``), the repo registry from
        ``registry_provider`` (default: config.toml through a
        ``RegistryLoader``, re-read when its mtime changes); the ``LOG_HANDLERS`` are
        built in ``order`` from the loaded settings.
    """
    store = SettingsStore(
        settings_path if settings_path is not None else default_settings_path()
    )
    handlers = log_handlers.build_log_handlers(
        log_handlers.LOG_HANDLERS, store.snapshot()
    )
    return HubEngine(
        options=options,
        sources=list(sources.SOURCES),
        cycles=list(cycles.CYCLES),
        selectors=list(rows.ROW_SELECTORS),
        contributors=list(assess.CONTRIBUTORS),
        view_modes=list(view_modes_module.VIEW_MODES),
        columns=list(columns.COLUMNS),
        link_builders=list(links.LINK_INDEX_BUILDERS),
        grouper=groups.GROUPER,
        actions=list(actions.ACTIONS),
        segments=list(footer.SEGMENTS),
        settings=store,
        on_snapshot=on_snapshot,
        registry=(
            registry_provider
            if registry_provider is not None
            else RegistryLoader().current
        ),
        interval_policy=BudgetIntervalPolicy(),
        log_handlers=handlers,
    )
