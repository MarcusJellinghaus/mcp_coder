"""The watch's step function: one snapshot in, the lines it prints out.

``Watch.step`` holds all snapshot → line logic; its timers run on the given
``now``, so tests drive them with a fake clock. Output order within a step:
build lines and the start check's ``newest`` lines (or the ``--since``
look-back's info lines), the ``  label:`` lines and
``log:`` blocks of newly finished builds, source-level GitHub check lines,
GitHub-read ``label:`` lines, repo-error lines, ``Jenkins error:`` lines, then
(when the start gate opens) the not-in-cache check and the start result or the
``watching`` line, then results: ``problem`` (wins over labels), ``stalled``,
``heartbeat``, label results, ``stuck``, ``waiting:`` lines and the follow-up
label timer, ``idle``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, time

from mcp_coder.jenkins_operations.builds import PROBLEM_STATUSES, describe
from mcp_coder.jenkins_operations.models import BuildInfo

from ..assess.jenkins_cell import JENKINS_CELL
from ..assess.jenkins_mismatch import MISMATCH
from ..model import HubSnapshot, IssueKey
from ..repos import RepoName
from ..sources.jenkins import BUILD_LIST
from .base import WatchBase
from .builds import (
    build_key,
    build_lines,
    build_ref,
    failed_log_lines,
    new_finished,
    stalled_lines,
    waits_for_agent,
)
from .labels import (
    failure_label,
    follow_up,
    is_failure,
    issue_status,
    label_commands,
    label_result,
    label_text,
    next_commands,
    waiting_text,
)
from .lines import entry_prefix
from .options import IDLE_MINUTES, Entry
from .since import Finding, look_back, window_builds, window_start
from .state import (
    Out,
    StepOutput,
    any_running,
    display_name,
    jenkins_state,
    newest,
)

__all__ = ["StepOutput", "Watch"]


class Watch(WatchBase):
    """Turns hub snapshots into the watch contract's lines."""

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
        self._prepare(out, snapshot)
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
        problems, turns = self._report_builds(out, snapshot, builds, opening)
        self._github_lines(out, snapshot)
        self._label_lines(out, snapshot, new_reads)
        self._repo_error_lines(out, snapshot)
        if (ended := self._jenkins_lines(out, jenkins, error)) is not None:
            return ended
        if opening:
            return self._open(out, snapshot, builds, problems, turns)
        if not state.started:
            return out.done()
        if (missing := self._not_in_cache(out, snapshot)) is not None:
            return missing
        return self._results(out, snapshot, builds, (problems, turns), new_reads)

    # ------------------------------------------------------------------ parts

    def _prepare(self, out: Out, snapshot: HubSnapshot) -> None:
        """Update the entries and watched keys before a step; fixed in these modes."""

    def _report_builds(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
        opening: bool,
    ) -> tuple[list[Entry], list[tuple[str, BuildInfo]]]:
        """Run the start check or the look-back; report newly finished builds.

        Returns:
            The entries with a bad end, and mode ``all``'s failure log labels.
        """
        problems: list[Entry] = []
        if opening and self.options.since is not None:
            self._look_back(out, snapshot, self.options.since)
        elif opening and not self.options.watch_only:
            problems = self._start_check(out, builds)
        turns: list[tuple[str, BuildInfo]] = []
        if self._state.started or opening:
            problems.extend(self._finished(out, snapshot, turns))
        return problems, turns

    def _results(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
        reported: tuple[list[Entry], list[tuple[str, BuildInfo]]],
        new_reads: set[RepoName],
    ) -> StepOutput:
        """Return the first result after the start, else the step's output.

        Returns:
            ``problem`` (wins over labels), a failure log label, then the
            running, label and row checks, a GitHub failure label, ``idle``.
        """
        problems, turns = reported
        if problems:
            return self._end(out, "problem", self._ordered(problems), "")
        if turns:
            return self._label_turn(out, *turns[0])
        if any(any_running(own) for own in builds.values()):
            self._state.idle_anchor = out.now
        for check in (self._running_checks, self._label_results, self._row_checks):
            if (ended := check(out, snapshot, builds)) is not None:
                return ended
        if (
            ended := self._failure_labels(out, snapshot, builds, new_reads)
        ) is not None:
            return ended
        return self._idle(out, snapshot, builds)

    def _start_check(
        self, out: Out, builds: Mapping[IssueKey, Sequence[BuildInfo]]
    ) -> list[Entry]:
        """Print each entry's newest finished build (rows with a running build: none).

        Mode ``all`` checks the newest of all watched builds, once, and only
        while none of them runs.

        Returns:
            The entries whose newest build ended failure, unstable or aborted.
        """
        groups = [(entry, builds.get(entry.key, ())) for entry in self._entries]
        if self.options.mode == "all":
            every = [b for own in builds.values() for b in own]
            top_all = newest(every)
            if top_all is not None and (key := self._build_key(top_all)) is not None:
                groups = [(Entry("", key), every)]
        problems: list[Entry] = []
        for entry, own in groups:
            if any(build.status == "running" for build in own):
                continue
            top = newest(own)
            if top is None:
                continue
            out.say(f"newest {describe(top)}")
            if top.status in PROBLEM_STATUSES:
                problems.append(entry)
        return problems

    def _look_back(self, out: Out, snapshot: HubSnapshot, since: float | time) -> None:
        """``--since``: print the look-back's info lines; keep its findings.

        The finding lines print right before the start result (``_open``).
        Mode ``all`` checks the GitHub labels of the issues it checked.
        """
        every = self._listed_builds(snapshot)
        lines, findings = look_back(
            every, since, out.now, self._build_key, self._watched
        )
        for line in lines:
            out.say(line)
        self._state.findings = findings
        if self.options.mode == "all":
            start = window_start(since, out.now)
            checked = window_builds(every, start, self._build_key, self._watched)
            self._state.label_keys.update(checked)

    def _finding_line(self, finding: Finding) -> str:
        """Return ``unresolved <entry, else <section> #<issue>>: <job> #<n> <status>``."""
        key, build = finding.key, finding.build
        name = self._entry(key).name or f"{self._section(key)} #{key[1]}"
        return f"unresolved {name}: {build.job_path} #{build.number} {build.status}"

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

    def _label_before(
        self, snapshot: HubSnapshot, key: IssueKey
    ) -> tuple[str, ...] | None:
        """Return the row's previous status: the last ``label:`` line, else the cache."""
        es = self._state.entries.get(key)
        if es is not None:
            return es.printed
        issue = snapshot.issues.get(key)
        return issue_status(issue) if issue is not None else None

    def _finished(
        self, out: Out, snapshot: HubSnapshot, turns: list[tuple[str, BuildInfo]]
    ) -> list[Entry]:
        """Print the ``  label:`` line and the failed builds' ``log:`` blocks.

        Mode ``all``: a log label without ``failure: true`` prints the
        all-builds label line; one with it is added to ``turns``.

        Returns:
            The entries of the new builds that ended failure, unstable or aborted.
        """
        problems: list[Entry] = []
        all_mode = self.options.mode == "all"
        for finished in new_finished(snapshot, self._state.seen, self._watched):
            entry = self._entry(finished.key)
            if all_mode:
                self._state.label_keys.add(finished.key)
            label_line = None
            if finished.log_label is not None:
                before = self._label_before(snapshot, finished.key)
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
                continue
            if label_line is not None:
                out.lines.append(label_line)
            label = finished.log_label
            if all_mode and label is not None:
                if is_failure(label, self._labels):
                    turns.append((label, finished.build))
                else:
                    out.say(f"label {label}: {build_ref(finished.build)}")
        return problems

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
        bot_repos = snapshot.launch_repos.get("bot", ())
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
        if stuck:
            return self._end(out, "stuck", stuck, detail)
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

    def _label_lines(
        self, out: Out, snapshot: HubSnapshot, new_reads: set[RepoName]
    ) -> None:
        """Print the ``label:`` (and ``PR created``) lines of the new reads.

        With ``--watch-only`` the reads before the start (modes ``issue`` and
        ``issues``) print nothing and decide nothing; their labels are not
        recorded, so the first read after the start prints them as a change.
        """
        for entry in self._entries:
            if self._section(entry.key) in new_reads:
                self._label_line(out, snapshot, entry)

    def _label_line(self, out: Out, snapshot: HubSnapshot, entry: Entry) -> None:
        """Take one read of the entry: arm its label result, print a changed label."""
        state = self._state
        before_start = not state.started
        issue = snapshot.issues.get(entry.key)
        if issue is None:
            return
        es = state.entries[entry.key]
        status = issue_status(issue)
        es.empty_reads = es.empty_reads + 1 if not status else 0
        es.decide = not (before_start and self.options.watch_only)
        if before_start and self.options.watch_only and self.options.mode != "epic":
            return
        cell = self._cell(snapshot, entry.key)
        ignored = cell is not None and bool(cell.ignore)
        closed = issue["state"] == "closed"
        if not status and es.empty_reads < 2 and not (closed or ignored):
            return  # a gap while the coordinator dispatches
        if status == es.printed:
            return
        es.printed = status
        es.first_seen = out.now
        state.idle_anchor = out.now
        prefix = entry_prefix(entry)
        out.say(f"{prefix}{label_text(status)}")
        if follow_up(status, self._labels):
            out.say(f"{prefix}PR created")

    def _watching_text(self) -> str:
        """Return the ``watching`` line's target: the entries, or ``all builds``."""
        if self.options.mode == "all":
            return "all builds"
        if self.options.mode == "issue":
            return ",".join(str(entry.key[1]) for entry in self._entries)
        return ",".join(entry.name for entry in self._entries) or "none"

    def _open(
        self,
        out: Out,
        snapshot: HubSnapshot,
        builds: Mapping[IssueKey, Sequence[BuildInfo]],
        problems: Sequence[Entry],
        turns: Sequence[tuple[str, BuildInfo]],
    ) -> StepOutput:
        """Open the start gate: not-in-cache check, start result or ``watching``.

        Start results in order: ``problem``, a failure log label, the
        ``--since`` findings (``unresolved``), then the label results.

        Returns:
            The step's output; ends the watch on a missing entry or a result.
        """
        state = self._state
        state.started = True
        state.started_at = state.idle_anchor = out.now
        if (missing := self._not_in_cache(out, snapshot)) is not None:
            return missing
        if problems:
            return self._end(out, "problem", self._ordered(problems), "")
        if turns:
            return self._label_turn(out, *turns[0])
        if state.findings:
            for finding in state.findings:
                out.say(self._finding_line(finding))
            hit = [self._entry(finding.key) for finding in state.findings]
            count = str(len(hit)) if self.options.mode == "all" else ""
            return self._end(out, "unresolved", hit, count)
        if not self.options.watch_only:
            ended = self._label_results(out, snapshot, builds)
            if ended is None:
                ended = self._failure_labels(out, snapshot, builds, None)
            if ended is not None:
                return ended
        known = sum(len(own) for own in builds.values())
        out.say(f"watching {self._watching_text()}; {known} builds known")
        return out.done()

    def _not_in_cache(self, out: Out, snapshot: HubSnapshot) -> StepOutput | None:
        """Check each entry once its repo was read successfully (no repo error).

        Returns:
            Exit 2 with one stderr line per entry not in the issue cache;
            ``None`` when every checked entry is cached.
        """
        missing: list[Entry] = []
        for entry in self._entries:
            es = self._state.entries[entry.key]
            if es.cache_checked:
                continue
            section = self._section(entry.key)
            repo = snapshot.repos.get(section) if section is not None else None
            if repo is None or repo.last_fetched is None or repo.error is not None:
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
