"""Tests for ``WatchScope``: the watched keys and the settings they drive."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.app import WatchScope
from mcp_coder.hub.core.favourite_entries import LOCAL_FAVOURITES_KEY
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import MemorySettingsStore
from tests.hub.builders import make_registry

Calls = list[tuple[str, Any, Any]]


def _registry_with_jobs(*job_repos: str) -> RepoRegistry:
    """Return ``a``, ``b``, ``c``; the named repos get an ``executor_job_path``."""
    registry = make_registry("a", "b", "c")
    return RepoRegistry(
        refs=tuple(
            (
                dataclasses.replace(ref, executor_job_path=f"jobs/{ref.name}")
                if ref.name in job_repos
                else ref
            )
            for ref in registry.refs
        )
    )


def _scope(
    store: MemorySettingsStore, registry: RepoRegistry | None = None
) -> WatchScope:
    current = registry if registry is not None else make_registry("a", "b", "c")
    return WatchScope(store, lambda: (current, None))


def _show(store: MemorySettingsStore) -> dict[str, Any]:
    return {name: store.get(f"repos.{name}.show") for name in ("a", "b", "c")}


@pytest.fixture(name="store")
def fixture_store(tmp_path: Path) -> MemorySettingsStore:
    """An in-memory store over a missing ``hub.json``."""
    return MemorySettingsStore(tmp_path / "hub.json")


@pytest.fixture(name="calls")
def fixture_calls(store: MemorySettingsStore) -> Calls:
    """Every change callback of ``store``, as ``(path, old, new)``."""
    calls: Calls = []
    store.set_on_change(lambda path, old, new: calls.append((path, old, new)))
    return calls


def test_keys_empty_before_set_keys(store: MemorySettingsStore) -> None:
    assert _scope(store).keys() == frozenset()


def test_keys_are_canonicalised_and_unknown_returned(
    store: MemorySettingsStore,
) -> None:
    scope = _scope(store)

    unknown = scope.set_keys([("OWNER/A", 1), ("x/y", 2)])

    assert unknown == frozenset({("x/y", 2)})
    assert scope.keys() == frozenset({("owner/a", 1)})


def test_watched_mode_writes_favourites_and_show(store: MemorySettingsStore) -> None:
    scope = _scope(store)

    scope.set_keys([("owner/b", 2), ("owner/a", 1)])

    assert store.get(LOCAL_FAVOURITES_KEY) == ["owner/a#1", "owner/b#2"]
    assert _show(store) == {"a": True, "b": True, "c": False}


def test_all_unknown_keeps_previous_state(
    store: MemorySettingsStore, calls: Calls
) -> None:
    scope = _scope(store)
    scope.set_keys([("owner/a", 1)])
    calls.clear()

    unknown = scope.set_keys([("x/y", 2)])

    assert unknown == frozenset({("x/y", 2)})
    assert scope.keys() == frozenset({("owner/a", 1)})
    assert store.get(LOCAL_FAVOURITES_KEY) == ["owner/a#1"]
    assert _show(store) == {"a": True, "b": False, "c": False}
    assert not calls


def test_all_unknown_on_fresh_scope_writes_nothing(
    store: MemorySettingsStore, calls: Calls
) -> None:
    scope = _scope(store)

    assert scope.set_keys([("x/y", 2)]) == frozenset({("x/y", 2)})

    assert scope.keys() == frozenset()
    assert not calls


def test_all_builds_mode(store: MemorySettingsStore) -> None:
    scope = _scope(store, _registry_with_jobs("a", "c"))

    assert scope.set_keys([]) == frozenset()

    assert scope.keys() == frozenset()
    assert store.get(LOCAL_FAVOURITES_KEY) == []
    assert _show(store) == {"a": True, "b": False, "c": True}


def test_all_builds_mode_after_watched_mode(store: MemorySettingsStore) -> None:
    scope = _scope(store, _registry_with_jobs("b"))
    scope.set_keys([("owner/a", 1)])

    scope.set_keys([])

    assert scope.keys() == frozenset()
    assert store.get(LOCAL_FAVOURITES_KEY) == []
    assert _show(store) == {"a": False, "b": True, "c": False}


def test_runtime_change_updates_keys_favourites_and_show(
    store: MemorySettingsStore, calls: Calls
) -> None:
    scope = _scope(store)
    scope.set_keys([("owner/a", 1)])
    calls.clear()

    scope.set_keys([("owner/c", 3)])

    assert scope.keys() == frozenset({("owner/c", 3)})
    assert store.get(LOCAL_FAVOURITES_KEY) == ["owner/c#3"]
    assert _show(store) == {"a": False, "b": False, "c": True}
    show_calls = {path: new for path, _old, new in calls if path.endswith(".show")}
    assert show_calls == {
        "repos.a.show": False,
        "repos.b.show": False,
        "repos.c.show": True,
    }


def test_unchanged_set_writes_nothing(store: MemorySettingsStore, calls: Calls) -> None:
    scope = _scope(store)
    scope.set_keys([("owner/a", 1), ("owner/b", 2)])
    store.update(LOCAL_FAVOURITES_KEY, lambda _old: ["owner/b#2"])
    calls.clear()

    assert scope.set_keys([("OWNER/A", 1), ("owner/b", 2)]) == frozenset()

    assert not calls
    assert store.get(LOCAL_FAVOURITES_KEY) == ["owner/b#2"]
    assert scope.keys() == frozenset({("owner/a", 1), ("owner/b", 2)})
