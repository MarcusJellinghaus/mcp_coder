"""The watch's step function: one snapshot in, the lines it prints out.

``Watch.step`` holds all snapshot → line logic; its timers run on the given
``now``, so tests drive them with a fake clock. Output order within a step:
build lines and the start check's ``newest`` lines, the ``  label:`` lines and
``log:`` blocks of newly finished builds, source-level GitHub check lines,
GitHub-read ``label:`` lines, repo-error lines, ``Jenkins error:`` lines, then
(when the start gate opens) the not-in-cache check and the start result or the
``watching`` line, then results: ``problem`` (wins over labels), ``stalled``,
``heartbeat``, label results, ``stuck``, ``waiting:`` lines and the follow-up
label timer, ``idle``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from mcp_coder.jenkins_operations.builds import PROBLEM_STATUSES, describe
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_operations.models import BuildInfo

from ..assess.jenkins_cell import JENKINS_CELL
from ..assess.jenkins_mismatch import MISMATCH
from ..assess.whose_turn import WHOSE_TURN, WhoseTurn
from ..labels import LabelCatalogue
from ..model import HubSnapshot, IssueKey, RowView
from ..repos import RepoName, RepoRegistry
from ..sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from ..sources.jenkins import BUILD_LIST, BuildList, build_issue
from ..sources.pr_health import SOURCE_NAME as PR_HEALTH
from .builds import (
    build_key,
    build_lines,
    failed_log_lines,
    new_finished,
    stalled_lines,
    waits_for_agent,
)
from .labels import (
    follow_up,
    issue_status,
    label_result,
    label_text,
    next_commands,
    waiting_text,
)
from .lines import entry_prefix, listed, result_text
from .options import IDLE_MINUTES, JENKINS_ERROR_WINDOW, Entry, WatchOptions
from .state import (
    EntryState,
    JenkinsState,
    Out,
    StepOutput,
    WatchState,
    display_name,
    jenkins_state,
    newest,
)

_GITHUB_SOURCES = (ISSUE_CACHE, PR_HEALTH)
_FAILED = "GitHub check failed: {error}; watching the builds only"
_WORKS_AGAIN = "GitHub check works again"

__all__ = ["StepOutput", "Watch"]


class Watch:
    """Turns hub snapshots into the watch contract's lines."""

    def __init__(
        self,
        options: WatchOptions,
        *,
        log_cache: LogCache,
        labels: LabelCatalogue,
        registry: RepoRegistry,
    ) -> None:
        """Hold the options, the shared log cache, the labels and the registry.

        ``registry`` is the one the engine uses: it maps builds to issues and
        an entry's full name to its config section.
        """
        self.options = options
        self.log_cache = log_cache
        self._labels = labels
        self._registry = registry
        self._state = WatchState()
        self._keys = frozenset(entry.key for entry in options.entries)
        for entry in options.entries:
            self._state.entries[entry.key] = EntryState()

    # ------------------------------------------------------------------ lookups

    def _section(self, key: IssueKey) -> RepoName | None:
        """Return the config section of the key's repo; ``None`` if unknown."""
        ref = self._registry.by_full_name(key[0])
        return ref.name if ref is not None else None

    def _watched_repos(self) -> list[RepoName]:
        """Return the sections of the watched entries, the epic and mode ``all``."""
        keys = [entry.key for entry in self.options.entries]
        if self.options.epic is not None:
            keys.append(self.options.epic)
        names = [name for name in map(self._section, keys) if name is not None]
        names.extend(sorted(self.options.repos))
        return list(dict.fromkeys(names))

    def _builds(self, snapshot: HubSnapshot) -> dict[IssueKey, list[BuildInfo]]:
        """Return the listed builds of the watched keys, by key."""
        fact = snapshot.global_facts.get(BUILD_LIST)
        build_list: BuildList | None = fact.value if fact is not None else None
        found: dict[IssueKey, list[BuildInfo]] = {}
        for build in build_list.builds if build_list is not None else ():
            mapped = build_issue(build, self._registry)
            if mapped is not None and mapped[0] in self._keys:
                found.setdefault(mapped[0], []).append(build)
        return found

    @staticmethod
    def _row(snapshot: HubSnapshot, key: IssueKey) -> RowView | None:
        """Return the row of the key; context rows included."""
        return next((row for row in snapshot.rows if row.key == key), None)

    def _cell(self, snapshot: HubSnapshot, key: IssueKey) -> WhoseTurn | None:
        """Return the row's ``WHOSE_TURN`` cell; ``None`` without row or cell."""
        row = self._row(snapshot, key)
        return row.cells.get(WHOSE_TURN) if row is not None else None

    def _suffix(self) -> str:
        """Return ``; listed HH:MM:SS``; mode ``issue`` names no listing."""
        if self.options.mode == "issue":
            return ""
        return listed(self._state.listed_at)

    def _issue_cache_failed(self, snapshot: HubSnapshot) -> bool:
        """Return whether the issue-cache source's last run failed."""
        state = snapshot.sources.get(ISSUE_CACHE)
        return state is not None and state.last_error is not None

    # ------------------------------------------------------------------ step

    def step(self, snapshot: HubSnapshot | None, now: datetime) -> StepOutput:
        """Return the lines of one snapshot (or of a timer step on the last one).

        Returns:
            The step's lines; ``exit_code`` is set when the watch ends.
        """
        out = Out(now)
        if snapshot is None:
            return out.done()
        state = self._state
        jenkins, error = jenkins_state(snapshot)
        if jenkins == "good":
            fact = snapshot.global_facts.get(BUILD_LIST)
            if fact is not None and fact.error is None:
                state.listed_at = fact.fetched_at
        builds = self._builds(snapshot)
        new_reads = self._new_reads(snapshot)
        opening = not state.started and jenkins == "good" and self._gate_ready(snapshot)
        if jenkins == "good":
            self._build_lines(out, builds)
        problems: list[Entry] = []
        if opening and not self.options.watch_only:
            problems = self._start_check(out, builds)
        if state.started or opening:
            problems.extend(self._finished(out, snapshot))
        self._github_lines(out, snapshot)
        self._label_lines(out, snapshot, new_reads)
        self._repo_error_lines(out, snapshot)
        if (ended := self._jenkins_lines(out, jenkins, error)) is not None:
            return ended
        if opening:
            return self._open(out, snapshot, builds, problems)
        if not state.started:
            return out.done()
        if (missing := self._not_in_cache(out, snapshot)) is not None:
            return missing
        if problems:
            return self._end(out, "problem", list(dict.fromkeys(problems)), "")
        if any(b.status == "running" for own in builds.values() for b in own):
            state.idle_anchor = now
        for check in (self._running_checks, self._label_results, self._row_checks):
            if (ended := check(out, snapshot, builds)) is not None:
                return ended
        return self._idle(out, snapshot)

    # ------------------------------------------------------------------ parts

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

    def _start_check(
        self, out: Out, builds: Mapping[IssueKey, Sequence[BuildInfo]]
    ) -> list[Entry]:
        """Print each entry's newest finished build (rows with a running build: none).

        Returns:
            The entries whose newest build ended failure, unstable or aborted.
        """
        problems: list[Entry] = []
        for entry in self.options.entries:
            own = builds.get(entry.key, ())
            if any(build.status == "running" for build in own):
                continue
            top = newest(own)
            if top is None:
                continue
            out.say(f"newest {describe(top)}")
            if top.status in PROBLEM_STATUSES:
                problems.append(entry)
        return problems

    def _build_lines(
        self, out: Out, builds: Mapping[IssueKey, Sequence[BuildInfo]]
    ) -> None:
        """Print each watched build that is new or changed its status.

        The first listing prints the running builds only; the finished ones
        are the start check's.
        """
        own = [build for listed_builds in builds.values() for build in listed_builds]
        first = self._state.statuses is None
        shown = [b for b in own if b.status == "running"] if first else own
        for line in build_lines(self._state.statuses or {}, shown):
            out.say(line)
        self._state.statuses = {build_key(b): b.status for b in own}

    def _finished(self, out: Out, snapshot: HubSnapshot) -> list[Entry]:
        """Print the ``  label:`` line and the failed builds' ``log:`` blocks.

        Returns:
            The entries of the new builds that ended failure, unstable or aborted.
        """
        problems: list[Entry] = []
        by_key = {entry.key: entry for entry in self.options.entries}
        for finished in new_finished(
            snapshot, self._state.seen, self._keys.__contains__
        ):
            entry = by_key[finished.key]
            label_line = None
            if finished.log_label is not None:
                before = self._state.entries[finished.key].printed
                label_line = f"  label: {','.join(before or ()) or 'none'} → {finished.log_label}"
            if finished.build.status in PROBLEM_STATUSES:
                out.lines.extend(
                    failed_log_lines(
                        finished,
                        self.log_cache,
                        self.options.log_dir,
                        label_line,
                        out.now.astimezone(),
                    )
                )
                problems.append(entry)
            elif label_line is not None:
                out.lines.append(label_line)
        return problems

    def _running_checks(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
    ) -> StepOutput | None:
        """End with ``stalled`` (a quiet log) or ``heartbeat`` (``--report`` passed).

        Returns:
            The result; ``None`` when neither applies.
        """
        for entry in self.options.entries:
            row = self._row(snapshot, entry.key)
            cell = row.cells.get(JENKINS_CELL) if row is not None else None
            tail = cell.log_tail if cell is not None else None
            if tail is None or tail.quiet_since is None:
                continue
            build = next(
                (
                    b
                    for b in builds.get(entry.key, ())
                    if b.number == tail.number and b.status == "running"
                ),
                None,
            )
            if build is None:
                continue
            minutes = int(self.options.stall.total_seconds() // 60)
            head, saved = stalled_lines(
                build, tail, self.options.log_dir, minutes, out.now.astimezone()
            )
            out.say(head)
            out.lines.append(saved)
            return self._end(out, "stalled", [entry], "")
        running = [b for own in builds.values() for b in own if b.status == "running"]
        started = self._state.started_at
        if not running or started is None or out.now - started < self.options.report:
            return None
        for build in sorted(running, key=lambda b: (b.timestamp, b.number)):
            out.say(f"still {describe(build)}")
        return self._end(out, "heartbeat", (), "")

    def _row_checks(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
    ) -> StepOutput | None:
        """Apply the ``MISMATCH`` cell (``stuck``, ``waiting:``) and the follow-up timer.

        Returns:
            ``stuck`` for M1–M3, the follow-up timer's ``your-turn``, else ``None``.
        """
        bot_repos = snapshot.launch_repos.get("bot", ())
        for entry in self.options.entries:
            row = self._row(snapshot, entry.key)
            if row is None:
                continue
            es = self._state.entries[entry.key]
            mismatch = row.cells.get(MISMATCH)
            if mismatch is not None and mismatch.kind != "waiting":
                label = row.status.name if row.status is not None else "none"
                detail = f"{label} ({mismatch.reason})"
                return self._end(out, "stuck", [entry], detail)
            text = None
            if mismatch is not None:
                text = waiting_text(mismatch, row.repo_name in bot_repos)
                if text != es.waiting:
                    out.say(f"{entry_prefix(entry)}{text}")
            es.waiting = text
            if (
                ended := self._follow_up_timer(out, snapshot, entry, builds)
            ) is not None:
                return ended
        return None

    def _follow_up_timer(
        self,
        out: Out,
        snapshot: HubSnapshot,
        entry: Entry,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
    ) -> StepOutput | None:
        """Mode ``issue``: a ``bots_follow_up`` label unchanged for ``IDLE_MINUTES``.

        A build of the repo's executor job waiting for an agent restarts the
        timer instead.

        Returns:
            ``your-turn <label>`` (no ``next:``) once the timer ran out; else ``None``.
        """
        es = self._state.entries[entry.key]
        cell = self._cell(snapshot, entry.key)
        if (
            self.options.mode != "issue"
            or cell is None
            or cell.kind != "keep_watching"
            or not follow_up(cell.labels, self._labels)
            or es.first_seen is None
            or out.now - es.first_seen < IDLE_MINUTES
            or any(b.status == "running" for b in builds.get(entry.key, ()))
        ):
            return None
        ref = self._registry.by_full_name(entry.key[0])
        if waits_for_agent(
            snapshot, ref.executor_job_path if ref is not None else None
        ):
            out.say(
                f"{entry_prefix(entry)}executor build waits for an agent; timer restarted"
            )
            es.first_seen = out.now
            return None
        return self._end(out, "your-turn", [entry], ",".join(cell.labels))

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

    def _label_lines(
        self, out: Out, snapshot: HubSnapshot, new_reads: set[RepoName]
    ) -> None:
        """Print the ``label:`` (and ``PR created``) lines of the new reads.

        With ``--watch-only`` the reads before the start (modes ``issue`` and
        ``issues``) print nothing and decide nothing; their labels are not
        recorded, so the first read after the start prints them as a change.
        """
        state = self._state
        before_start = not state.started
        silent = (
            before_start
            and self.options.watch_only
            and self.options.mode in ("issue", "issues")
        )
        for entry in self.options.entries:
            if self._section(entry.key) not in new_reads:
                continue
            issue = snapshot.issues.get(entry.key)
            if issue is None:
                continue
            es = state.entries[entry.key]
            status = issue_status(issue)
            es.empty_reads = es.empty_reads + 1 if not status else 0
            es.decide = not (before_start and self.options.watch_only)
            if silent:
                continue
            cell = self._cell(snapshot, entry.key)
            ignored = cell is not None and bool(cell.ignore)
            closed = issue["state"] == "closed"
            if not status and es.empty_reads < 2 and not (closed or ignored):
                continue  # a gap while the coordinator dispatches
            if status == es.printed:
                continue
            es.printed = status
            es.first_seen = out.now
            state.idle_anchor = out.now
            prefix = entry_prefix(entry)
            out.say(f"{prefix}{label_text(status)}")
            if follow_up(status, self._labels):
                out.say(f"{prefix}PR created")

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

    def _watching_text(self) -> str:
        """Return the ``watching`` line's target: the entries, or ``all builds``."""
        if self.options.mode == "all":
            return "all builds"
        if self.options.mode == "issue":
            return ",".join(str(entry.key[1]) for entry in self.options.entries)
        return ",".join(entry.name for entry in self.options.entries) or "none"

    def _open(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
        problems: Sequence[Entry],
    ) -> StepOutput:
        """Open the start gate: not-in-cache check, start result or ``watching``.

        Returns:
            The step's output; ends the watch on a missing entry or a result.
        """
        self._state.started = True
        self._state.started_at = self._state.idle_anchor = out.now
        if (missing := self._not_in_cache(out, snapshot)) is not None:
            return missing
        if problems:
            return self._end(out, "problem", list(dict.fromkeys(problems)), "")
        if (
            not self.options.watch_only
            and (ended := self._label_results(out, snapshot, builds)) is not None
        ):
            return ended
        known = sum(len(own) for own in builds.values())
        out.say(f"watching {self._watching_text()}; {known} builds known")
        return out.done()

    def _not_in_cache(self, out: Out, snapshot: HubSnapshot) -> StepOutput | None:
        """Check each entry once its repo was read successfully.

        Returns:
            Exit 2 with one stderr line per entry not in the issue cache;
            ``None`` when every checked entry is cached.
        """
        missing: list[Entry] = []
        for entry in self.options.entries:
            es = self._state.entries[entry.key]
            if es.cache_checked:
                continue
            section = self._section(entry.key)
            repo = snapshot.repos.get(section) if section is not None else None
            if repo is None or repo.last_fetched is None:
                continue
            es.cache_checked = True
            if entry.key not in snapshot.issues:
                missing.append(entry)
        if not missing:
            return None
        out.errors.extend(f"{display_name(e)}: not in the issue cache" for e in missing)
        return out.done(2)

    def _label_results(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
    ) -> StepOutput | None:
        """Decide the pending reads of entries without a running build.

        Returns:
            The first label result (``your-turn`` after its ``next:`` line,
            or ``done``); ``None`` while no read decides.
        """
        for entry in self.options.entries:
            es = self._state.entries[entry.key]
            if not es.decide:
                continue
            if any(b.status == "running" for b in builds.get(entry.key, ())):
                continue  # the build's own result wins
            es.decide = False
            issue = snapshot.issues.get(entry.key)
            if issue is None:
                continue
            if issue["state"] == "closed":
                return self._end(out, "done", [entry], "closed")
            cell = self._cell(snapshot, entry.key)
            if cell is None:
                continue
            if not cell.labels and not cell.ignore and es.empty_reads < 2:
                continue
            decided = label_result(cell)
            if decided is None:
                continue
            commands = next_commands(cell, self._labels)
            if commands is not None:
                out.say(f"{entry_prefix(entry)}next: {commands}")
            return self._end(out, decided[0], [entry], decided[1])
        return None

    def _holds(self, snapshot: HubSnapshot) -> bool:
        """Return whether a known label of a readable repo holds the watch.

        A pickup label waiting for its build (``waiting:``) does not hold it.
        """
        if self._issue_cache_failed(snapshot):
            return False
        for entry in self.options.entries:
            section = self._section(entry.key)
            repo = snapshot.repos.get(section) if section is not None else None
            if repo is not None and repo.error is not None:
                continue
            es = self._state.entries[entry.key]
            if es.printed and es.waiting is None:
                return True
        return False

    def _idle(self, out: Out, snapshot: HubSnapshot) -> StepOutput:
        """End with ``idle`` once nothing ran and no label held for ``--idle``.

        Returns:
            The ``idle`` result, else the step's output so far.
        """
        anchor = self._state.idle_anchor
        if (
            anchor is None
            or self._holds(snapshot)
            or out.now - anchor < self.options.idle
        ):
            return out.done()
        return self._end(out, "idle", (), "")

    def _end(
        self, out: Out, name: str, entries: Sequence[Entry], detail: str
    ) -> StepOutput:
        """Print the ``RESULT:`` line and end the watch.

        Returns:
            The step's output with exit code 0.
        """
        out.say(result_text(name, entries, detail) + self._suffix())
        return out.done(0)
