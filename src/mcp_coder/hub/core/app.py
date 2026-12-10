"""Engine factory: wires the registries into a ``HubEngine`` (D-24).

The registry lists are read as module attributes at call time, so a test can
monkeypatch them before building an engine.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path

from . import (
    actions,
    assess,
    columns,
    cycles,
    footer,
    groups,
    instance,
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
    single_instance: bool = False,
    lock_path: Path | None = None,
) -> HubEngine:
    """Build an engine from the registered sources, cycles and stages.

    With ``single_instance`` the hub lock (``lock_path``, default: the user's
    ``hub.lock``) is taken first, so a second hub fails with ``FileLockTimeout``
    before it touches ``hub.log``; ``HubEngine.stop`` releases it. A failed
    build releases it too.

    Returns:
        The engine, not started; ``hub.json`` is loaded from ``settings_path``
        (default: the user's ``hub.json``), the repo registry from
        ``registry_provider`` (default: config.toml through a
        ``RegistryLoader``, re-read when its mtime changes); the ``LOG_HANDLERS`` are
        built in ``order`` from the loaded settings.
    """
    resources = ExitStack()
    try:
        if single_instance:
            instance.hold_instance_lock(
                resources,
                lock_path if lock_path is not None else instance.default_lock_path(),
            )
        return _build(options, on_snapshot, settings_path, registry_provider, resources)
    except BaseException:
        resources.close()
        raise


def _build(
    options: HubOptions,
    on_snapshot: Callable[[HubSnapshot], None],
    settings_path: Path | None,
    registry_provider: RegistryProvider | None,
    resources: ExitStack,
) -> HubEngine:
    """Load the settings and build the log handlers and the engine.

    The store's ``hub-settings`` writer is started here; ``resources`` closes
    it, so a failed build ends the thread.

    Returns:
        The engine, owning ``resources``.
    """
    store = SettingsStore(
        settings_path if settings_path is not None else default_settings_path()
    )
    store.start_writer()
    resources.callback(store.close)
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
        resources=resources,
    )
