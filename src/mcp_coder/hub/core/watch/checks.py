"""The watch's result checks after the start (``Watch``'s second base).

Each check reads the snapshot and the watch state and returns the ``RESULT:``
it ends the watch with, or ``None``: ``stalled`` / ``heartbeat``, the label
results, the ``MISMATCH`` cell (``stuck``, ``waiting:``) with the follow-up
label timer, mode ``all``'s GitHub failure label, and ``idle``. The report of a
build list that stays old (``_check_listing``) ends nothing and comes before
any result. ``step.Watch`` decides the order.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from mcp_coder.jenkins_operations.builds import describe
from mcp_coder.jenkins_operations.label_mismatch import MismatchResult
from mcp_coder.jenkins_operations.models import BuildInfo

from ..assess.jenkins_cell import JENKINS_CELL
from ..assess.jenkins_mismatch import MISMATCH, waiting_on_job
from ..model import HubSnapshot, IssueKey, RowView
from ..repos import RepoName
from .base import WatchBase
from .builds import build_ref, stalled_lines
from .labels import (
    failure_label,
    follow_up,
    label_commands,
    label_result,
    next_commands,
    waiting_cause,
    waiting_line,
    waiting_text,
)
from .lines import entry_prefix, listed
from .options import IDLE_MINUTES, JENKINS_ERROR_WINDOW, Entry
from .state import Out, StepOutput, any_running, listing_fresh, newest, wait_start


class WatchChecks(WatchBase):
    """The checks that end a started watch with a result."""

    def _check_listing(self, out: Out, snapshot: HubSnapshot) -> bool:
        """Print when the build list stays old, and when it is fresh again.

        The error window counts from the first step that saw the old list, not
        from the list's age, so nothing prints right after the computer wakes.

        Returns:
            Whether the build list is fresh.
        """
        state = self._state
        at = listed(state.listed_at).removeprefix("; ")
        if listing_fresh(snapshot, out.now):
            if state.old_list_said:
                out.say(f"Jenkins build list is fresh again: {at}")
            state.old_list_since, state.old_list_said = None, False
            return True
        state.old_list_since = state.old_list_since or out.now
        if (
            not state.old_list_said
            and out.now - state.old_list_since >= JENKINS_ERROR_WINDOW
        ):
            out.say(f"Jenkins build list is old: {at}")
            state.old_list_said = True
        return False

    def _label_turn(self, out: Out, label: str, build: BuildInfo) -> StepOutput:
        """Print ``next:`` (when the label has commands), then ``your-turn``.

        Returns:
            ``your-turn <label>; #<n> <display name>``.
        """
        commands = label_commands(label, self._labels)
        if commands is not None:
            out.say(f"next: {commands}")
        return self._end(out, "your-turn", (), f"{label}; {build_ref(build)}")

    def _failure_labels(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
        reads: set[RepoName] | None,
    ) -> StepOutput | None:
        """Mode ``all``: end on a checked issue's GitHub failure label (no log read).

        Checked: the issues of the look-back and those with a running or newly
        finished build, once none of their builds runs; ``reads`` limits the
        check to those repos (the new reads), ``None`` checks every repo.

        Returns:
            ``your-turn <label>; #<n> <display name>`` naming the issue's
            newest build; ``None`` while no checked issue has a failure label.
        """
        if self.options.mode != "all":
            return None
        keys = self._state.label_keys
        keys.update(k for k, own in builds.items() if any_running(own))
        for key in sorted(keys):
            own = builds.get(key, ())
            if any_running(own) or (
                reads is not None and self._section(key) not in reads
            ):
                continue
            issue = snapshot.issues.get(key)
            label = failure_label(issue, self._labels) if issue is not None else None
            top = newest(own)
            if label is not None and top is not None:
                return self._label_turn(out, label, top)
        return None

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
        for row in self._rows(snapshot):
            entry = self._entry(row.key)
            cell = row.cells.get(JENKINS_CELL)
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

        Every entry stuck with the same detail as the first is named.

        Returns:
            ``stuck`` for M1–M3, the follow-up timer's ``your-turn``, else ``None``.
        """
        stuck: list[Entry] = []
        detail = ""
        for entry in self._entries:
            row = self._row(snapshot, entry.key)
            if row is None:
                continue
            es = self._state.entries[entry.key]
            mismatch = row.cells.get(MISMATCH)
            if mismatch is not None and mismatch.kind != "waiting":
                label = row.status.name if row.status is not None else "none"
                stuck_detail = f"{label} ({mismatch.reason})"
                if not stuck or stuck_detail == detail:
                    detail = stuck_detail
                    stuck.append(entry)
                continue
            if stuck:
                continue
            es.wait_from = wait_start(
                es.wait_from, es.first_seen, builds.get(entry.key, ())
            )
            self._waiting(out, snapshot, entry, row, mismatch, es.wait_from)
            if (
                ended := self._follow_up_timer(out, snapshot, entry, builds)
            ) is not None:
                return ended
        if stuck:
            return self._end(out, "stuck", stuck, detail)
        return None

    def _waiting(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        out: Out,
        snapshot: HubSnapshot,
        entry: Entry,
        row: RowView,
        mismatch: MismatchResult | None,
        since: datetime | None,
    ) -> str | None:
        """Print ``waiting:`` when its cause changed; remember the cause.

        Returns:
            The waiting text (``EVENT: waiting`` detail); ``None`` when not waiting.
        """
        es = self._state.entries[entry.key]
        if mismatch is None:
            es.waiting = None
            return None
        text = waiting_text(
            mismatch, row.repo_name in snapshot.launch_repos.get("bot", ())
        )
        cause = waiting_cause(text)
        if cause != es.waiting:
            out.say(entry_prefix(entry) + waiting_line(text, since))
        es.waiting = cause
        return text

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
        if waiting_on_job(
            snapshot.global_facts, ref.executor_job_path if ref is not None else None
        ):
            out.say(
                f"{entry_prefix(entry)}executor build waits for an agent; timer restarted"
            )
            es.first_seen = out.now
            return None
        return self._end(out, "your-turn", [entry], ",".join(cell.labels))

    def _label_results(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
    ) -> StepOutput | None:
        """Decide the pending reads of entries without a running build.

        Every entry deciding the same result and detail as the first is named.

        Returns:
            The first label result (``your-turn`` after its ``next:`` lines,
            or ``done``); ``None`` while no read decides.
        """
        result: tuple[str, str] | None = None
        named: list[Entry] = []
        nexts: list[str] = []
        for entry in self._entries:
            es = self._state.entries[entry.key]
            if not es.decide:
                continue
            if any(b.status == "running" for b in builds.get(entry.key, ())):
                continue  # the build's own result wins
            es.decide = False
            decided = self._decide(snapshot, entry)
            if decided is None or result not in (None, decided[:2]):
                continue
            result = decided[:2]
            named.append(entry)
            if decided[2] is not None:
                nexts.append(f"{entry_prefix(entry)}next: {decided[2]}")
        if result is None:
            return None
        for line in nexts:
            out.say(line)
        return self._end(out, result[0], named, result[1])

    def _decide(
        self, snapshot: HubSnapshot, entry: Entry
    ) -> tuple[str, str, str | None] | None:
        """Return the entry's label result, detail and ``next:`` commands.

        A closed issue is ``done closed``, whatever its labels or PR.

        Returns:
            ``None`` while the read decides nothing.
        """
        issue = snapshot.issues.get(entry.key)
        if issue is None:
            return None
        if issue["state"] == "closed":
            return "done", "closed", None
        cell = self._cell(snapshot, entry.key)
        es = self._state.entries[entry.key]
        if cell is None or (not cell.labels and not cell.ignore and es.empty_reads < 2):
            return None
        decided = label_result(cell)
        if decided is None:
            return None
        return decided[0], decided[1], next_commands(cell, self._labels)

    def _holds(self, snapshot: HubSnapshot) -> bool:
        """Return whether a known label of a readable repo holds the watch.

        A pickup label waiting for its build (``waiting:``) does not hold it.
        """
        if self._issue_cache_failed(snapshot):
            return False
        for entry in self._entries:
            section = self._section(entry.key)
            repo = snapshot.repos.get(section) if section is not None else None
            if repo is not None and repo.error is not None:
                continue
            es = self._state.entries[entry.key]
            if es.printed and es.waiting is None:
                return True
        return False

    def _idle(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
    ) -> StepOutput:
        """End with ``idle`` once nothing ran and no label held for ``--idle``.

        Returns:
            The ``idle`` result (mode ``all``: ``idle; newest <build line>``),
            else the step's output so far.
        """
        anchor = self._state.idle_anchor
        if (
            anchor is None
            or self._holds(snapshot)
            or out.now - anchor < self.options.idle
        ):
            return out.done()
        top = newest(b for own in builds.values() for b in own)
        detail = ""
        if self.options.mode == "all" and top is not None:
            detail = f"; newest {describe(top)}"
        return self._end(out, "idle", (), detail)
