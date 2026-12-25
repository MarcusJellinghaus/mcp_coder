"""Epic mode of the watch: entries derived from each snapshot, results as events.

Each step re-reads ``run.toml`` when it changed (``RunConfigReader``),
computes the run set (``epic_run.run_set``: sub-issues, the epic body's
``## Children in other repos`` refs, ``added``) and asks for ``{epic} |
members | outside blockers of configured repos`` as the watched keys when
that set changed. Before the start, open members at a bot or follow-up label
join; after it, the events of the current entries come first, then the joins
of the same read. A result is an ``EVENT:`` line and the watch goes on; only
``RESULT: done <epic>`` ends it: the epic closed, or every unheld member
finished. ``--issues``, ``--since`` and ``--watch-only`` do not apply.

Decision events (``epic_run.plan``: ``analyse``, ``final-round``,
``close-blocker``, ``merge``, ``outside-blocker``, ``nothing-left``) and the
run folder's ``status.md`` need GitHub data only: before the start they come
from every step whose watched repos were read (``_before_start``, also while
Jenkins is down), after it once per step after the entry events. Each prints
when its key's state differs from the last one sent; a key without a pending
decision is cleared, so its return fires again. ``nothing-left`` waits for
``NOTHING_LEFT_HOLD`` and a newer successful read of every watched repo.

A Jenkins outage never ends it: ``jenkins-down`` once after the error window,
``jenkins-back`` once on recovery. ``stuck`` / ``waiting`` are decided only on
a fresh build listing (``LISTING_FRESH``); after a stale spell (outage, sleep)
every wait restarts at the first fresh listing.

What the epic remembers: the ``(entry, state)`` pairs of its ``your-turn`` /
``done`` events (an entry leaves after one and joins again only at another
state), the keys of its other entry events, each printed once, the last
decision state per key and the last ``status.md`` text.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.jenkins_operations.builds import describe
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_operations.models import BuildInfo

from ..assess.jenkins_cell import JENKINS_CELL
from ..assess.jenkins_mismatch import MISMATCH
from ..assess.pr_cell import PR_CELL, PrCell
from ..model import HubSnapshot, IssueKey
from ..repos import RepoRegistry
from ..sources.jenkins import BUILD_LIST, FINISHED_BUILDS
from .builds import LogFetch, build_key, named, stalled_lines
from .epic import (
    EntryState,
    entry_name,
    entry_state,
    epic_done,
    is_member,
    no_candidates_note,
)
from .epic_run import (
    UNWATCHED_REPO,
    Decision,
    Plan,
    RunSet,
    plan,
    run_set,
    status_markdown,
)
from .lines import entry_prefix, event_text, result_text, stamped
from .options import (
    JENKINS_ERROR_WINDOW,
    LISTING_FRESH,
    QUIET_LINE_AFTER,
    Entry,
    WatchOptions,
)
from .run_state import RunConfigReader, write_status
from .state import (
    JenkinsState,
    Out,
    StepOutput,
    any_running,
    jenkins_state,
    wait_start,
)
from .step import Watch

Builds = Mapping[IssueKey, Sequence[BuildInfo]]

QUIET_LINE = "still watching"
"""Epic mode's quiet-period line: no ``EVENT:``, so ``/epic_run`` does not act."""

NOTHING_LEFT = "nothing-left"
STATUS_FILE = "status.md"

NOTHING_LEFT_HOLD = timedelta(minutes=2)
"""How long ``nothing-left`` must hold, and be confirmed by a newer read, before it is sent."""


class EpicWatch(Watch):  # pylint: disable=too-many-instance-attributes
    """``Watch`` of mode ``epic``: the entries follow the epic's sub-issues."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        options: WatchOptions,
        *,
        log_cache: LogCache,
        labels: LabelCatalogue,
        registry: RepoRegistry,
        fetch_log: LogFetch | None = None,
    ) -> None:
        """Hold the epic and the reader of the run folder's ``run.toml``.

        ``options.entries``, ``since`` and ``watch_only`` are ignored: the
        entries come from the run set, and the CLI rejects those flags.

        Raises:
            ValueError: ``options.epic`` is not set.
        """
        options = dataclasses.replace(options, entries=(), since=None, watch_only=False)
        super().__init__(
            options,
            log_cache=log_cache,
            labels=labels,
            registry=registry,
            fetch_log=fetch_log,
        )
        if options.epic is None:
            raise ValueError("epic mode needs options.epic")
        self._epic: IssueKey = options.epic
        self._reader = RunConfigReader(options.log_dir / "run.toml", self._epic[0])
        self._run = RunSet((), (), ())
        self._noted_keys: set[IssueKey] = set()
        self._scope = frozenset({self._epic})
        self._scope_changed = False
        self._reported: set[tuple[IssueKey, EntryState]] = set()
        self._events: set[tuple[object, ...]] = set()
        self._noted = False
        self._said_at: datetime | None = None
        self._jenkins_down = False
        self._stale = False
        self._fresh_since: datetime | None = None
        self._sent: dict[IssueKey, tuple[object, ...] | None] = {}
        """The last decision state printed per key; ``None``: none pending."""
        self._status_text: str | None = None
        """The text of the last written ``status.md``."""
        self._nothing_left_since: datetime | None = None
        """When the plan first showed ``_nothing_left_state``; ``None``: work pending."""
        self._nothing_left_state: tuple[object, ...] | None = None
        """The last waiting state the plan showed; ``None``: work pending."""

    # ------------------------------------------------------------------ step

    def step(self, snapshot: HubSnapshot | None, now: datetime) -> StepOutput:
        """Add ``still watching`` after ``QUIET_LINE_AFTER`` without a printed line.

        The quiet line also prints before the start gate opens, so a watch
        whose Jenkins is down at start keeps the follower alive.

        Returns:
            ``Watch.step``'s output, or the quiet line when it has none.
        """
        self._track_freshness(snapshot, now)
        output = super().step(snapshot, now)
        if output.lines or self._said_at is None:
            self._said_at = now
            return output
        if (
            output.exit_code is None
            and self._said_at is not None
            and now - self._said_at >= QUIET_LINE_AFTER
        ):
            self._said_at = now
            return dataclasses.replace(output, lines=(stamped(now, QUIET_LINE),))
        return output

    def _jenkins_lines(
        self, out: Out, jenkins: JenkinsState | None, error: str | None
    ) -> StepOutput | None:
        """Epic mode: ``jenkins-down`` once after the window, ``jenkins-back`` once after it.

        ``Jenkins error:`` still prints at the outage start.

        Returns:
            Always ``None``: a Jenkins outage never ends an epic watch.
        """
        state = self._state
        if jenkins == "good":
            state.jenkins_error_since = None
            if self._jenkins_down:
                self._jenkins_down = False
                out.say("jenkins-back")
            return None
        if jenkins != "failed":
            return None
        if state.jenkins_error_since is None:
            state.jenkins_error_since = out.now
            out.say(f"Jenkins error: {error}")
            return None
        if (
            not self._jenkins_down
            and out.now - state.jenkins_error_since >= JENKINS_ERROR_WINDOW
        ):
            self._jenkins_down = True
            out.say(f"jenkins-down: {error}")
        return None

    @staticmethod
    def _listing_fresh(snapshot: HubSnapshot, now: datetime) -> bool:
        """Return whether Jenkins is good and ``BUILD_LIST`` was fetched within ``LISTING_FRESH``."""
        jenkins, _ = jenkins_state(snapshot)
        fact = snapshot.global_facts.get(BUILD_LIST)
        return (
            jenkins == "good"
            and fact is not None
            and fact.error is None
            and fact.fetched_at is not None
            and now - fact.fetched_at <= LISTING_FRESH
        )

    def _track_freshness(self, snapshot: HubSnapshot | None, now: datetime) -> None:
        """Record the first fresh listing after a stale spell in ``_fresh_since``.

        Time without a fresh listing (outage, sleep) does not count towards a
        wait: ``_row_event`` restarts each wait at ``_fresh_since``.
        """
        if snapshot is None:
            return
        if not self._listing_fresh(snapshot, now):
            self._stale = True
            return
        if self._stale:
            self._stale = False
            self._fresh_since = snapshot.global_facts[BUILD_LIST].fetched_at

    # ------------------------------------------------------------------ lookups

    def _entry(self, key: IssueKey) -> Entry:
        """Return the key's entry; a candidate is named after the epic's repo."""
        return self._by_key.get(key) or Entry(entry_name(key, self._epic), key)

    def _read(self, snapshot: HubSnapshot, key: IssueKey) -> bool:
        """Return whether the key's repo was read and has no error."""
        section = self._section(key)
        repo = snapshot.repos.get(section) if section is not None else None
        return repo is not None and repo.last_fetched is not None and repo.error is None

    @staticmethod
    def _closed(snapshot: HubSnapshot, key: IssueKey) -> bool:
        """Return whether the cache holds the issue as closed."""
        issue = snapshot.issues.get(key)
        return issue is not None and issue["state"] == "closed"

    def _state_key(
        self, snapshot: HubSnapshot, builds: Builds, key: IssueKey
    ) -> tuple[IssueKey, EntryState]:
        """Return ``(key, state)``: the pair a ``your-turn`` / ``done`` event records."""
        return key, entry_state(snapshot, key, builds.get(key, ()))

    def _joins(self, snapshot: HubSnapshot, builds: Builds, key: IssueKey) -> bool:
        """Return whether a candidate joins: a member at an unreported state."""
        return (
            is_member(snapshot, key, self._labels)
            and self._state_key(snapshot, builds, key) not in self._reported
        )

    def _assign(self, entries: Sequence[Entry]) -> None:
        """Set the entries in run-set order.

        Members come from the cache, so their not-in-cache check is skipped.
        """
        order = {key: n for n, key in enumerate(self._run.members)}
        self._set_entries(sorted(entries, key=lambda e: order.get(e.key, len(order))))
        for entry in entries:
            self._state.entries[entry.key].cache_checked = True

    def _fresh(self, key: tuple[object, ...]) -> bool:
        """Return whether an event key is new, and remember it."""
        if key in self._events:
            return False
        self._events.add(key)
        return True

    def _event(self, out: Out, name: str, entry: Entry, detail: str) -> None:
        """Print ``EVENT: <name> <entry>[ <detail>]; listed HH:MM:SS``."""
        out.say(event_text(name, entry, detail) + self._suffix())

    # ------------------------------------------------------------------ entries

    def _prepare(self, out: Out, snapshot: HubSnapshot) -> None:
        """Read ``run.toml``; derive the run set; leave non-members; before the start, join.

        The watch scope is the epic, the members and the outside blockers of
        configured repos, so those get their labels and parent cached.
        """
        if (note := self._reader.read()) is not None:
            out.say(note)
        self._run = run_set(
            self._epic,
            snapshot.issues,
            snapshot.links,
            self._reader.config.added,
            self._registry,
            self._labels,
        )
        found = self._run.members
        scope = frozenset({self._epic, *self._run.scope(self._registry)})
        self._scope_changed = scope != self._scope
        if self._scope_changed:
            self._scope = out.keys = scope
        kept = [e for e in self._entries if e.key in found]
        open_found = [key for key in found if not self._closed(snapshot, key)]
        watched = frozenset({*open_found, *(e.key for e in kept)})
        self._baseline(snapshot, watched - self._keys)
        self._keys = watched
        if not self._state.started:
            builds = self._builds(snapshot)
            current = {entry.key for entry in kept}
            kept.extend(
                self._entry(key)
                for key in found
                if key not in current and self._joins(snapshot, builds, key)
            )
        self._assign(kept)
        if not self._noted and not found and self._read(snapshot, self._epic):
            self._noted = True
            out.say(no_candidates_note(self._epic[1], snapshot.issues.get(self._epic)))
        self._not_offered_notes(out)

    def _not_offered_notes(self, out: Out) -> None:
        """Print ``note: <entry>: <reason>; watched, not offered`` once per key.

        For each outside blocker whose reason is settled and set, and each
        child in a repo without a ``[coordinator.repos.*]`` section.
        """
        reasons = [
            (item.key, item.reason)
            for item in self._run.outside
            if item.known and item.reason
        ]
        reasons += [(key, UNWATCHED_REPO) for key in self._run.unwatched_children]
        for key, reason in reasons:
            if key in self._noted_keys:
                continue
            self._noted_keys.add(key)
            out.say(
                f"note: {entry_name(key, self._epic)}: {reason}; watched, not offered"
            )

    def _baseline(self, snapshot: HubSnapshot, new: frozenset[IssueKey]) -> None:
        """Count the builds of newly watched keys as seen: no build line, no result.

        Before the start only finished builds: the start prints running ones.
        A running build without a name of its own is not recorded: its line
        prints once it is named.
        """
        if not new:
            return
        started = self._state.started
        fact = snapshot.global_facts.get(FINISHED_BUILDS)
        if started and fact is not None and fact.value is not None:
            self._state.seen.update(
                build_key(item.build) for item in fact.value if item.key in new
            )
        statuses = self._state.statuses
        if statuses is None:
            return
        for build in self._listed_builds(snapshot):
            running = build.status == "running"
            if running and not (started and named(build)):
                continue
            if self._build_key(build) in new:
                statuses[build_key(build)] = build.status

    def _gate_ready(self, snapshot: HubSnapshot) -> bool:
        """Wait also for a snapshot taken after the watched keys last changed.

        Returns:
            Whether the start gate may open on this snapshot.
        """
        return not self._scope_changed and super()._gate_ready(snapshot)

    def _join(self, out: Out, snapshot: HubSnapshot, builds: Builds) -> list[Entry]:
        """Join the open members now at a bot or follow-up label; print their label.

        Returns:
            The joined entries, in run-set order.
        """
        current = set(self._by_key)
        joined = [
            self._entry(key)
            for key in self._run.members
            if key not in current and self._joins(snapshot, builds, key)
        ]
        if joined:
            self._assign([*self._entries, *joined])
            for entry in joined:
                self._label_line(out, snapshot, entry)
        return joined

    # ------------------------------------------------------------------ results

    def _open(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Builds,
        problems: Sequence[Entry],
        turns: Sequence[tuple[str, BuildInfo]],
    ) -> StepOutput:
        """Open the start gate: ``watching``, then the step's events.

        Returns:
            The start's events; ``RESULT: done <epic>`` when the epic is done.
        """
        state = self._state
        state.started = True
        state.started_at = state.idle_anchor = out.now
        known = sum(len(own) for own in builds.values())
        out.say(f"watching {self._watching_text()}; {known} builds known")
        return self._results(
            out, snapshot, builds, (list(problems), list(turns)), set()
        )

    def _results(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Builds,
        reported: tuple[list[Entry], list[tuple[str, BuildInfo]]],
        new_reads: object,
    ) -> StepOutput:
        """Print the events of the entries, then of the joins; end when the epic is done.

        A failing build of a member that is no entry joins it. The epic is
        done when it is closed or every unheld member is finished: held
        members do not keep the run open.

        Returns:
            ``RESULT: done <epic>`` (exit 0), else the step's output.
        """
        del new_reads
        for entry in self._ordered(reported[0]):
            if entry.key not in self._by_key:
                self._assign([*self._entries, entry])
                self._state.entries[entry.key].decide = False
            # the failed build is this state's stuck reason (M3) too
            self._events.add(("stuck", *self._state_key(snapshot, builds, entry.key)))
            self._event(out, "problem", entry, "")
        self._entry_events(out, snapshot, builds, self._entries)
        self._entry_events(out, snapshot, builds, self._join(out, snapshot, builds))
        self._decision_events(out, snapshot)
        if epic_done(
            snapshot,
            self._epic,
            self._unheld(),
            self._labels,
            lambda k: self._read(snapshot, k),
        ):
            out.say(result_text("done", (), str(self._epic[1])) + self._suffix())
            return out.done(0)
        self._assign(
            [
                e
                for e in self._entries
                if self._state_key(snapshot, builds, e.key) not in self._reported
            ]
        )
        return out.done()

    def _before_start(self, out: Out, snapshot: HubSnapshot) -> StepOutput:
        """Before the start: the decision events and ``status.md`` once GitHub was read.

        They need the watched repos read and an unchanged scope only (the
        GitHub half of the start gate), so a Jenkins outage at start does not
        hold them back.

        Returns:
            The step's output, without an exit code.
        """
        if self._gate_ready(snapshot):
            self._decision_events(out, snapshot)
        return out.done()

    def _decision_events(self, out: Out, snapshot: HubSnapshot) -> None:
        """Print each decision whose state differs from the last one sent; write ``status.md``.

        A key without a pending decision (held, moved on) is cleared, so its
        return fires again; ``nothing-left`` is kept under the epic's key and
        is pending once ``_nothing_left_confirmed`` and stays so while its
        state (members, outside blockers) holds; a new state is held again.
        """
        prs: dict[IssueKey, PrCell] = {}
        for row in snapshot.rows:
            cell = row.cells.get(PR_CELL)
            if cell is not None:
                prs[row.key] = cell
        result = plan(
            self._epic,
            snapshot.issues,
            snapshot.links,
            prs,
            self._run,
            self._reader.config,
            self._labels,
        )
        pending = [(d, self._entry(d.key)) for d in result.decisions]
        state = None if result.waiting is None else (NOTHING_LEFT, *result.waiting)
        if state != self._nothing_left_state:
            # A new waiting state (other members) restarts the hold.
            self._nothing_left_state = state
            self._nothing_left_since = None if state is None else out.now
        # The state already sent skips the hold: a later read error must not
        # clear it, or the next good read sends it again.
        if (
            result.waiting is not None
            and state is not None
            and (
                self._sent.get(self._epic) == state
                or self._nothing_left_confirmed(snapshot, out.now)
            )
        ):
            members, outside = result.waiting
            detail = f"(outside: {','.join(outside)})" if outside else ""
            pending.append(
                (
                    Decision(NOTHING_LEFT, self._epic, detail, state),
                    Entry(",".join(members), self._epic),
                )
            )
        current = {decision.key for decision, _ in pending}
        for decision, entry in pending:
            if self._sent.get(decision.key) == decision.state:
                continue
            self._sent[decision.key] = decision.state
            self._event(out, decision.name, entry, decision.detail)
        for key in self._sent:
            if key not in current:
                self._sent[key] = None
        self._write_status(result)

    def _nothing_left_confirmed(self, snapshot: HubSnapshot, now: datetime) -> bool:
        """Return whether nothing-left held for NOTHING_LEFT_HOLD and every watched repo was read since.

        A repo counts as read since when it has a ``last_fetched`` newer than
        the first sighting and no error, so a label swap or a lagging blocker
        count seen by one read gives no event.
        """
        since = self._nothing_left_since
        if since is None or now - since < NOTHING_LEFT_HOLD:
            return False
        for name in self._watched_repos():
            repo = snapshot.repos.get(name)
            if (
                repo is None
                or repo.error is not None
                or repo.last_fetched is None
                or repo.last_fetched <= since
            ):
                return False
        return True

    def _write_status(self, result: Plan) -> None:
        """Rewrite the run folder's ``status.md`` when its text changed.

        A failed replace keeps the old text unrecorded, so the next step retries.
        """
        text = status_markdown(
            entry_name(self._epic, self._epic), self._reader.config.merge, result.rows
        )
        if text == self._status_text:
            return
        if write_status(self.options.log_dir / STATUS_FILE, text):
            self._status_text = text

    def _unheld(self) -> list[IssueKey]:
        """Return the run set's members not in ``run.toml``'s ``held``."""
        held = {
            self._registry.canonical_key(repo, number) or (repo, number)
            for repo, number in self._reader.config.held
        }
        return [key for key in self._run.members if key not in held]

    def _entry_events(
        self, out: Out, snapshot: HubSnapshot, builds: Builds, entries: Sequence[Entry]
    ) -> None:
        """Print the entries' ``stalled``, ``heartbeat``, label and row events."""
        for entry in entries:
            self._stalled(out, snapshot, entry, builds.get(entry.key, ()))
        for entry in entries:
            self._heartbeat(out, entry, builds.get(entry.key, ()))
        for entry in entries:
            self._label_event(out, snapshot, entry, builds)
        for entry in entries:
            state_key = self._state_key(snapshot, builds, entry.key)
            if state_key not in self._reported:
                self._row_event(
                    out, snapshot, entry, state_key, builds.get(entry.key, ())
                )

    def _stalled(
        self, out: Out, snapshot: HubSnapshot, entry: Entry, own: Sequence[BuildInfo]
    ) -> None:
        """Once per quiet spell of the entry's named running build: tail, ``EVENT: stalled``."""
        row = self._row(snapshot, entry.key)
        cell = row.cells.get(JENKINS_CELL) if row is not None else None
        tail = cell.log_tail if cell is not None else None
        if tail is None or tail.quiet_since is None:
            return
        build = next(
            (
                b
                for b in own
                if b.number == tail.number and b.status == "running" and named(b)
            ),
            None,
        )
        if build is None or not self._fresh(
            ("stalled", entry.key, build_key(build), tail.quiet_since)
        ):
            return
        minutes = int(self.options.stall.total_seconds() // 60)
        head, saved = stalled_lines(
            build, tail, self.options.log_dir, minutes, out.now.astimezone()
        )
        out.say(head)
        out.lines.append(saved)
        self._event(out, "stalled", entry, "")

    def _heartbeat(self, out: Out, entry: Entry, own: Sequence[BuildInfo]) -> None:
        """Once per ``--report`` interval from a running build's start: ``still``, event.

        A running build without a name of its own gets none, as its
        ``running`` line waits for the name.
        """
        for build in sorted(own, key=lambda b: (b.timestamp, b.number)):
            if build.status != "running" or not named(build):
                continue
            intervals = (out.now - build.timestamp) // self.options.report
            if intervals < 1 or not self._fresh(
                ("heartbeat", entry.key, build_key(build), intervals)
            ):
                continue
            out.say(f"still {describe(build)}")
            self._event(out, "heartbeat", entry, "")

    def _label_event(
        self, out: Out, snapshot: HubSnapshot, entry: Entry, builds: Builds
    ) -> None:
        """Decide an armed read once the entry's build ended; once per state.

        An open issue without its row yet keeps the read armed. ``done``
        prints once per entry: a later label change of a closed issue is
        no new result.
        """
        es = self._state.entries[entry.key]
        issue = snapshot.issues.get(entry.key)
        if (
            not es.decide
            or any_running(builds.get(entry.key, ()))
            or (
                issue is not None
                and issue["state"] == "open"
                and self._cell(snapshot, entry.key) is None
            )
        ):
            return
        es.decide = False
        decided = self._decide(snapshot, entry)
        if decided is None:
            return
        state_key = self._state_key(snapshot, builds, entry.key)
        if state_key in self._reported:
            return
        self._reported.add(state_key)
        name, detail, commands = decided
        if name == "done" and not self._fresh(("done", entry.key)):
            return
        if commands is not None:
            out.say(f"{entry_prefix(entry)}next: {commands}")
        self._event(out, name, entry, detail)

    def _row_event(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        out: Out,
        snapshot: HubSnapshot,
        entry: Entry,
        state_key: tuple[IssueKey, EntryState],
        own: Sequence[BuildInfo],
    ) -> None:
        """Apply the ``MISMATCH`` cell: ``stuck`` once per state, ``waiting:`` lines.

        A pickup label held for ``--idle`` from the wait start (``wait_start``
        over the entry's builds ``own``, raised to the first fresh listing
        after a stale spell) gives one ``EVENT: waiting`` per wait. Nothing
        is decided on a stale build listing.
        """
        row = self._row(snapshot, entry.key)
        if row is None or not self._listing_fresh(snapshot, out.now):
            return
        es = self._state.entries[entry.key]
        mismatch = row.cells.get(MISMATCH)
        label = row.status.name if row.status is not None else "none"
        if mismatch is not None and mismatch.kind != "waiting":
            if self._fresh(("stuck", *state_key)):
                self._event(out, "stuck", entry, f"{label} ({mismatch.reason})")
            return
        since = wait_start(es.wait_from, es.first_seen, own)
        if since is not None and self._fresh_since is not None:
            since = max(since, self._fresh_since)
        es.wait_from = since
        text = self._waiting(out, snapshot, entry, row, mismatch, since)
        if text is None or since is None or out.now - since < self.options.idle:
            return
        if self._fresh(("waiting", entry.key, es.printed, since)):
            self._event(out, "waiting", entry, f"{label} ({text})")
