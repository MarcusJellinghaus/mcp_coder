"""The watch's step function: one snapshot in, the lines it prints out.

``Watch.step`` holds all snapshot → line logic; its timers run on the given
``now``, so tests drive them with a fake clock. Output order within a step:
build lines and the start check's ``newest`` lines with their ``log:``
blocks (or the ``--since``
look-back's info lines; its ``unresolved`` lines print at the start result,
each followed by its ``log:`` block), the ``  label:`` lines and
``log:`` blocks of newly finished builds, source-level GitHub check lines,
GitHub-read ``label:`` lines, repo-error lines, ``Jenkins error:`` lines, then
(when the start gate opens) the not-in-cache check and the start result or the
``watching`` line, then (on steps after the start) the ``Jenkins build list is
old`` / ``fresh again`` line, then results: ``problem`` (wins over labels), ``stalled``,
``heartbeat``, label results, ``stuck``, ``waiting:`` lines and the follow-up
label timer, ``idle``. The result checks themselves are ``checks.WatchChecks``.

``stuck``, ``waiting:``, the follow-up timer and ``idle`` are decided only on a
fresh build listing (``listing_fresh``, checked by ``_check_listing``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, time

from mcp_coder.jenkins_operations.builds import PROBLEM_STATUSES, describe
from mcp_coder.jenkins_operations.models import BuildInfo

from ..model import HubSnapshot, IssueKey
from ..repos import RepoName
from ..sources.jenkins import BUILD_LIST
from .builds import (
    build_key,
    build_lines,
    build_ref,
    failed_log_lines,
    fetched_log_lines,
    named,
    new_finished,
)
from .checks import WatchChecks
from .labels import (
    follow_up,
    is_failure,
    issue_status,
    label_text,
)
from .lines import entry_prefix
from .options import Entry
from .since import FINDING_LOGS, Finding, look_back, window_builds, window_start
from .state import (
    Out,
    StepOutput,
    any_running,
    display_name,
    jenkins_state,
    newest,
)

__all__ = ["StepOutput", "Watch"]


class Watch(WatchChecks):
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
            return self._before_start(out, snapshot)
        if (missing := self._not_in_cache(out, snapshot)) is not None:
            return missing
        return self._results(out, snapshot, builds, (problems, turns), new_reads)

    # ------------------------------------------------------------------ parts

    def _prepare(self, out: Out, snapshot: HubSnapshot) -> None:
        """Update the entries and watched keys before a step; fixed in these modes."""

    def _before_start(self, out: Out, snapshot: HubSnapshot) -> StepOutput:
        """Return the output of a step before the start gate opened; nothing more here.

        Returns:
            The step's output, without an exit code.
        """
        del snapshot
        return out.done()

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
        # Before any result, so the line about the build list precedes it.
        fresh = self._check_listing(out, snapshot)
        if problems:
            return self._end(out, "problem", self._ordered(problems), "")
        if turns:
            return self._label_turn(out, *turns[0])
        # An old build list may miss a running build: it decides no row, no idle.
        if not fresh or any(any_running(own) for own in builds.values()):
            self._state.idle_anchor = out.now
        checks = [self._running_checks, self._label_results]
        if fresh:
            checks.append(self._row_checks)
        for check in checks:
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
        while none of them runs. A build with a bad end gets its ``log:``
        block right after its ``newest`` line.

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
                self._log_block(out, top)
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

    def _log_block(self, out: Out, build: BuildInfo) -> None:
        """Print the ``log:`` block of a finished build, downloading its log if needed."""
        out.lines.extend(
            fetched_log_lines(
                build,
                self.log_cache,
                self.fetch_log,
                self.options.log_dir,
                out.now.astimezone(),
            )
        )

    def _finding_lines(self, out: Out) -> None:
        """Print each ``unresolved`` line; the newest ``FINDING_LOGS`` with their block."""
        findings = self._state.findings
        for n, finding in enumerate(findings):
            out.say(self._finding_line(finding))
            if n < FINDING_LOGS:
                self._log_block(out, finding.build)
        if (rest := len(findings) - FINDING_LOGS) > 0:
            out.say(f"look-back: {rest} older finding(s) without a log block")

    def _build_lines(
        self, out: Out, builds: Mapping[IssueKey, Sequence[BuildInfo]]
    ) -> None:
        """Print each watched build that is new or changed its status.

        The first listing prints the running builds only; the finished ones
        are the start check's. A running build without a name of its own is
        neither printed nor recorded, so its line prints once it is named.
        """
        own = [
            build
            for listed_builds in builds.values()
            for build in listed_builds
            if build.status != "running" or named(build)
        ]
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

        A log label equal to the row's previous status prints no ``  label:``
        line; a printed one is remembered in ``EntryState.logged``.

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
            log_label = finished.log_label
            if log_label is not None:
                before = self._label_before(snapshot, finished.key)
                if before != (log_label,):
                    label_line = (
                        f"  label: {','.join(before or ()) or 'none'} → {log_label}"
                    )
                    if (es := self._state.entries.get(finished.key)) is not None:
                        es.logged = log_label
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
            if all_mode and log_label is not None:
                if is_failure(log_label, self._labels):
                    turns.append((log_label, finished.build))
                else:
                    out.say(f"label {log_label}: {build_ref(finished.build)}")
        return problems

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
        """Take one read of the entry: arm its label result, print a changed label.

        A change to the label a log-scan ``  label:`` line already announced
        is recorded but not printed again; ``PR created`` still prints.
        """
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
        logged, es.logged = es.logged, None
        prefix = entry_prefix(entry)
        if status != (logged,):  # a log-scan line already announced it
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
            self._finding_lines(out)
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
