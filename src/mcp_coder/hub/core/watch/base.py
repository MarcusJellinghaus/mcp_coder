"""The watch's lookups, start gate and source error lines (``Watch``'s base).

Everything here reads the snapshot or prints the lines of a source error;
``step.Watch`` adds the start check, the builds and the results.
"""

from __future__ import annotations

from collections.abc import Sequence

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_operations.models import BuildInfo

from ..assess.whose_turn import WHOSE_TURN, WhoseTurn
from ..model import HubSnapshot, IssueKey, RowView
from ..repos import RepoName, RepoRegistry
from ..sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from ..sources.jenkins import BUILD_LIST, BuildList, build_issue
from ..sources.pr_health import SOURCE_NAME as PR_HEALTH
from .builds import LogFetch, jenkins_console_output
from .lines import listed, result_text
from .options import JENKINS_ERROR_WINDOW, Entry, WatchOptions
from .state import EntryState, JenkinsState, Out, StepOutput, WatchState

_GITHUB_SOURCES = (ISSUE_CACHE, PR_HEALTH)
_FAILED = "GitHub check failed: {error}; watching the builds only"
_WORKS_AGAIN = "GitHub check works again"


class WatchBase:
    """Options, state and snapshot lookups of a watch; its source error lines."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        options: WatchOptions,
        *,
        log_cache: LogCache,
        labels: LabelCatalogue,
        registry: RepoRegistry,
        fetch_log: LogFetch | None = None,
    ) -> None:
        """Hold the options, the shared log cache, the labels and the registry.

        ``registry`` is the one the engine uses: it maps builds to issues and
        an entry's full name to its config section. ``fetch_log`` downloads a
        log missing from the cache; the default creates its Jenkins client
        only when a log is fetched.
        """
        self.options = options
        self.log_cache = log_cache
        self.fetch_log = (
            fetch_log if fetch_log is not None else jenkins_console_output()
        )
        self._labels = labels
        self._registry = registry
        self._state = WatchState()
        self._entries: tuple[Entry, ...] = ()
        self._by_key: dict[IssueKey, Entry] = {}
        self._set_entries(options.entries)
        self._keys = frozenset(entry.key for entry in options.entries)
        """The watched keys (builds, repos); epic mode: open candidates and entries."""

    def _set_entries(self, entries: Sequence[Entry]) -> None:
        """Replace the current entries; a new entry's state starts empty."""
        self._entries = tuple(entries)
        self._by_key = {entry.key: entry for entry in self._entries}
        for entry in self._entries:
            self._state.entries.setdefault(entry.key, EntryState())

    # ------------------------------------------------------------------ lookups

    def _section(self, key: IssueKey) -> RepoName | None:
        """Return the config section of the key's repo; ``None`` if unknown."""
        ref = self._registry.by_full_name(key[0])
        return ref.name if ref is not None else None

    def _watched_repos(self) -> list[RepoName]:
        """Return the sections of the entries, watched keys, epic and mode ``all``."""
        keys = [entry.key for entry in self._entries]
        keys.extend(sorted(self._keys))
        if self.options.epic is not None:
            keys.append(self.options.epic)
        names = [name for name in map(self._section, keys) if name is not None]
        names.extend(sorted(self.options.repos))
        return list(dict.fromkeys(names))

    def _watched(self, key: IssueKey) -> bool:
        """Return whether a key is watched: an entry; mode ``all``: a key of ``repos``."""
        if self.options.mode == "all":
            return self._section(key) in self.options.repos
        return key in self._keys

    def _entry(self, key: IssueKey) -> Entry:
        """Return the key's entry; mode ``all``: an unnamed one."""
        return self._by_key.get(key) or Entry("", key)

    def _build_key(self, build: BuildInfo) -> IssueKey | None:
        """Return the issue of a build (registry spelling); ``None`` for none."""
        mapped = build_issue(build, self._registry)
        return mapped[0] if mapped is not None else None

    @staticmethod
    def _listed_builds(snapshot: HubSnapshot) -> tuple[BuildInfo, ...]:
        """Return every build of the ``BUILD_LIST`` fact; ``()`` without one."""
        fact = snapshot.global_facts.get(BUILD_LIST)
        build_list: BuildList | None = fact.value if fact is not None else None
        return build_list.builds if build_list is not None else ()

    def _builds(self, snapshot: HubSnapshot) -> dict[IssueKey, list[BuildInfo]]:
        """Return the listed builds of the watched keys, by key."""
        found: dict[IssueKey, list[BuildInfo]] = {}
        for build in self._listed_builds(snapshot):
            key = self._build_key(build)
            if key is not None and self._watched(key):
                found.setdefault(key, []).append(build)
        return found

    @staticmethod
    def _row(snapshot: HubSnapshot, key: IssueKey) -> RowView | None:
        """Return the row of the key; context rows included."""
        return next((row for row in snapshot.rows if row.key == key), None)

    def _rows(self, snapshot: HubSnapshot) -> list[RowView]:
        """Return the watched rows: the entries'; mode ``all``: those of ``repos``."""
        if self.options.mode == "all":
            return [r for r in snapshot.rows if r.repo_name in self.options.repos]
        return [r for e in self._entries if (r := self._row(snapshot, e.key))]

    def _cell(self, snapshot: HubSnapshot, key: IssueKey) -> WhoseTurn | None:
        """Return the row's ``WHOSE_TURN`` cell; ``None`` without row or cell."""
        row = self._row(snapshot, key)
        return row.cells.get(WHOSE_TURN) if row is not None else None

    def _listed(self) -> bool:
        """Return whether ``RESULT:`` lines end with ``; listed HH:MM:SS``.

        Modes ``all``, ``issues`` and ``epic`` name the last good listing
        (nothing before a Jenkins snapshot ran); mode ``issue`` never does.
        """
        return self.options.mode in ("all", "issues", "epic")

    def _ordered(self, entries: Sequence[Entry]) -> list[Entry]:
        """Return the entries once each, in current-entry order (others last)."""
        order = {entry.key: n for n, entry in enumerate(self._entries)}
        unique = list(dict.fromkeys(entries))
        return sorted(unique, key=lambda e: order.get(e.key, len(order)))

    def _suffix(self) -> str:
        """Return ``; listed HH:MM:SS`` (the last good ``BUILD_LIST``) or ``""``."""
        return listed(self._state.listed_at) if self._listed() else ""

    def _issue_cache_failed(self, snapshot: HubSnapshot) -> bool:
        """Return whether the issue-cache source's last run failed."""
        state = snapshot.sources.get(ISSUE_CACHE)
        return state is not None and state.last_error is not None

    # ------------------------------------------------------------------ start gate

    def _new_reads(self, snapshot: HubSnapshot) -> set[RepoName]:
        """Return the watched repos whose ``last_fetched`` changed since the last step."""
        new: set[RepoName] = set()
        for name in self._watched_repos():
            repo = snapshot.repos.get(name)
            fetched = repo.last_fetched if repo is not None else None
            if fetched is not None and fetched != self._state.fetched.get(name):
                new.add(name)
            self._state.fetched[name] = fetched
        return new

    def _gate_ready(self, snapshot: HubSnapshot) -> bool:
        """Return whether every watched repo was read (or failed), or the source failed."""
        if self._issue_cache_failed(snapshot):
            return True
        for name in self._watched_repos():
            repo = snapshot.repos.get(name)
            if repo is None or (repo.last_fetched is None and repo.error is None):
                return False
        return True

    # ------------------------------------------------------------------ errors

    def _github_lines(self, out: Out, snapshot: HubSnapshot) -> None:
        """Print a source turning to an error or recovering, once per change."""
        for name in _GITHUB_SOURCES:
            source = snapshot.sources.get(name)
            error = source.last_error if source is not None else None
            before = self._state.github_errors.get(name)
            if error is not None and before is None:
                out.say(_FAILED.format(error=error))
            elif error is None and before is not None:
                out.say(_WORKS_AGAIN)
            self._state.github_errors[name] = error

    def _repo_error_lines(self, out: Out, snapshot: HubSnapshot) -> None:
        """Print a watched repo entering or leaving its error, once per change."""
        for name in self._watched_repos():
            repo = snapshot.repos.get(name)
            error = repo.error if repo is not None else None
            before = self._state.repo_errors.get(name)
            if error is not None and before is None:
                out.say(_FAILED.format(error=f"{name}: {error}"))
            elif error is None and before is not None:
                out.say(_WORKS_AGAIN)
            self._state.repo_errors[name] = error

    def _jenkins_lines(
        self, out: Out, jenkins: JenkinsState | None, error: str | None
    ) -> StepOutput | None:
        """Print ``Jenkins error:`` at the outage start and after the window.

        Returns:
            The ``jenkins-error`` result (exit 3) once Jenkins failed for
            ``JENKINS_ERROR_WINDOW``; else ``None``.
        """
        state = self._state
        if jenkins != "failed":
            if jenkins == "good":
                state.jenkins_error_since = None
            return None
        if state.jenkins_error_since is None:
            state.jenkins_error_since = out.now
            out.say(f"Jenkins error: {error}")
            return None
        if out.now - state.jenkins_error_since < JENKINS_ERROR_WINDOW:
            return None
        out.say(f"Jenkins error: {error}")
        out.say(result_text("jenkins-error", (), "") + self._suffix())
        return out.done(3)

    def _end(
        self, out: Out, name: str, entries: Sequence[Entry], detail: str
    ) -> StepOutput:
        """Print the ``RESULT:`` line and end the watch.

        Returns:
            The step's output with exit code 0.
        """
        out.say(result_text(name, entries, detail) + self._suffix())
        return out.done(0)
