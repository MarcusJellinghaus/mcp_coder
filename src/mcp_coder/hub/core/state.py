"""Engine state: stored facts per producer, issue facts, memory and run states.

Every method takes the merge lock itself; nothing else touches the stored data.
"""

from __future__ import annotations

import dataclasses
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from mcp_coder.mcp_workspace_github import IssueData

from .memory import RowMemory
from .model import CycleState, Fact, IssueKey, PartKey, RepoName, SourceState
from .repos import RepoRegistry
from .results import ActionResult, CycleResult, SourceResult


@dataclass(frozen=True)
class StateView:  # pylint: disable=too-many-instance-attributes
    """Copy of the engine state taken under the merge lock for one publish."""

    issues: Mapping[IssueKey, Fact[IssueData]]
    row_facts: Mapping[str, Mapping[IssueKey, Fact[Any]]]
    global_facts: Mapping[str, Mapping[PartKey[Any], Fact[Any]]]
    memory: Mapping[IssueKey, RowMemory]
    sources: Mapping[str, SourceState]
    cycles: Mapping[str, CycleState]
    repo_fetched: Mapping[RepoName, datetime]
    repo_errors: Mapping[RepoName, str]


def _newer(new: Fact[IssueData], old: Fact[IssueData]) -> bool:
    """Return whether ``new`` replaces ``old``; ``None`` read time is the oldest."""
    if new.fetched_at is None:
        return old.fetched_at is None
    return old.fetched_at is None or new.fetched_at >= old.fetched_at


class EngineState:  # pylint: disable=too-many-instance-attributes
    """The merged results of every producer (source, cycle, action)."""

    def __init__(self, sources: Iterable[str] = (), cycles: Iterable[str] = ()) -> None:
        self.lock = threading.Lock()
        self._issues: dict[IssueKey, Fact[IssueData]] = {}
        self._row_facts: dict[str, dict[IssueKey, Fact[Any]]] = {}
        self._global_facts: dict[str, dict[PartKey[Any], Fact[Any]]] = {}
        self._memory: dict[IssueKey, RowMemory] = {}
        self._sources: dict[str, SourceState] = {n: SourceState() for n in sources}
        self._cycles: dict[str, CycleState] = {n: CycleState() for n in cycles}
        self._repo_fetched: dict[RepoName, datetime] = {}
        self._repo_errors: dict[RepoName, str] = {}
        # repo -> (producer that supplies its issue set, the repo's full name)
        self._repo_owner: dict[RepoName, tuple[str, str]] = {}
        self.busy_rows: set[IssueKey] = set()
        self.busy_repos: set[RepoName] = set()

    def try_start_row(self, key: IssueKey, busy_label: str | None) -> bool:
        """Take the row's action slot and set ``RowMemory.busy`` to the label.

        A ``None`` label shows no marker; the row is locked all the same.

        Returns:
            ``False`` when the row already runs an action.
        """
        with self.lock:
            if key in self.busy_rows:
                return False
            self.busy_rows.add(key)
            old = self._memory.get(key, RowMemory())
            self._memory[key] = dataclasses.replace(old, busy=busy_label)
            return True

    def finish_row(self, key: IssueKey) -> None:
        """Free the row's action slot and clear its busy marker (idempotent)."""
        with self.lock:
            self.busy_rows.discard(key)
            old = self._memory.get(key)
            if old is not None and old.busy is not None:
                self._memory[key] = dataclasses.replace(old, busy=None)

    def try_start_repo(self, repo: RepoName) -> bool:
        """Take the repo's action slot.

        Returns:
            ``False`` when a ``repo`` action already runs for it.
        """
        with self.lock:
            if repo in self.busy_repos:
                return False
            self.busy_repos.add(repo)
            return True

    def finish_repo(self, repo: RepoName) -> None:
        """Free the repo's action slot (idempotent)."""
        with self.lock:
            self.busy_repos.discard(repo)

    def _repo_keys(self, full_name: str) -> list[IssueKey]:
        wanted = full_name.casefold()
        return [key for key in self._issues if key[0].casefold() == wanted]

    def _mark_repo_issues(self, full_name: str, message: str) -> None:
        for key in self._repo_keys(full_name):
            self._issues[key] = dataclasses.replace(self._issues[key], error=message)

    def merge(
        self,
        producer: str | None,
        result: SourceResult | CycleResult | ActionResult,
        *,
        registry: RepoRegistry,
        replace_globals: bool,
    ) -> None:
        """Merge one result; ``producer`` is ``None`` for actions (no facts).

        Row facts of the producer are replaced; global facts are replaced when
        ``replace_globals`` (cycles), else updated (sources). Issues keep the
        newer read time; a repo in ``repo_fetched`` gets its issue set replaced.
        """
        with self.lock:
            for key, update in result.memory.items():
                self._memory[key] = update(self._memory.get(key, RowMemory()))
            for key, fact in result.issues.items():
                old = self._issues.get(key)
                if old is None or _newer(fact, old):
                    self._issues[key] = fact
            repo_fetched: Mapping[RepoName, datetime] = getattr(
                result, "repo_fetched", {}
            )
            for repo, fetched in repo_fetched.items():
                ref = registry.by_name(repo)
                if ref is not None:
                    for key in self._repo_keys(ref.full_name):
                        if key not in result.issues:
                            del self._issues[key]
                    if producer is not None:
                        self._repo_owner[repo] = (producer, ref.full_name)
                self._repo_fetched[repo] = fetched
                self._repo_errors.pop(repo, None)
            repo_errors: Mapping[RepoName, str] = getattr(result, "repo_errors", {})
            for repo, message in repo_errors.items():
                self._repo_errors[repo] = message
                ref = registry.by_name(repo)
                if ref is not None:
                    self._mark_repo_issues(ref.full_name, message)
            for key in result.removed_issues:
                self._issues.pop(key, None)
                for facts in self._row_facts.values():
                    facts.pop(key, None)
            if producer is None:
                return
            self._row_facts[producer] = dict(getattr(result, "facts", {}))
            new_globals: Mapping[PartKey[Any], Fact[Any]] = getattr(
                result, "global_facts", {}
            )
            if replace_globals:
                self._global_facts[producer] = dict(new_globals)
            else:
                self._global_facts[producer] = {
                    **self._global_facts.get(producer, {}),
                    **new_globals,
                }

    def mark_error(self, producer: str, message: str) -> None:
        """Set ``error`` on the producer's facts and on the issues of its repos.

        Values are kept; only ``Fact.error`` changes.
        """
        with self.lock:
            facts = self._row_facts.get(producer)
            if facts:
                self._row_facts[producer] = {
                    key: dataclasses.replace(fact, error=message)
                    for key, fact in facts.items()
                }
            globals_ = self._global_facts.get(producer)
            if globals_:
                self._global_facts[producer] = {
                    key: dataclasses.replace(fact, error=message)
                    for key, fact in globals_.items()
                }
            for owner, full_name in self._repo_owner.values():
                if owner == producer:
                    self._mark_repo_issues(full_name, message)

    def update_source(self, name: str, **changes: Any) -> None:
        """Replace fields of the source's ``SourceState``."""
        with self.lock:
            old = self._sources.get(name, SourceState())
            self._sources[name] = dataclasses.replace(old, **changes)

    def update_cycle(self, name: str, **changes: Any) -> None:
        """Replace fields of the cycle's ``CycleState``."""
        with self.lock:
            old = self._cycles.get(name, CycleState())
            self._cycles[name] = dataclasses.replace(old, **changes)

    def record_first_seen(
        self, seen: Mapping[IssueKey, tuple[str | None, datetime]]
    ) -> None:
        """Store ``RowMemory.status_first_seen_at`` per key."""
        if not seen:
            return
        with self.lock:
            for key, pair in seen.items():
                old = self._memory.get(key, RowMemory())
                self._memory[key] = dataclasses.replace(old, status_first_seen_at=pair)

    def record_seen_active(self, keys: Iterable[IssueKey]) -> None:
        """Set ``RowMemory.seen_active_open`` for each key."""
        with self.lock:
            for key in keys:
                old = self._memory.get(key, RowMemory())
                if not old.seen_active_open:
                    self._memory[key] = dataclasses.replace(old, seen_active_open=True)

    def view(self) -> StateView:
        """Return a copy of the state for one publish."""
        with self.lock:
            return StateView(
                issues=dict(self._issues),
                row_facts={p: dict(f) for p, f in self._row_facts.items()},
                global_facts={p: dict(f) for p, f in self._global_facts.items()},
                memory=dict(self._memory),
                sources=dict(self._sources),
                cycles=dict(self._cycles),
                repo_fetched=dict(self._repo_fetched),
                repo_errors=dict(self._repo_errors),
            )
