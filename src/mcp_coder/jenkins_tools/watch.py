"""Watch Jenkins builds and exit when something needs a look.

Watches one issue (--issue), a list of issues (--issues) or all builds.
First reports the current state: the running builds, else the newest build
(per issue in list mode), whose log it saves and scans; a bad end exits at
once, else the label rule below applies (both skipped with --watch-only). Then
polls the newest builds and prints new builds and status changes. A running
build is fine while its console log grows (checked every few minutes). Each
finished, stalled or reported build's log is saved and its command section
scanned (see mcp_coder.jenkins_operations.console_log; the label rule and the
GitHub read are in mcp_coder.jenkins_tools.watch_labels). Finished builds' logs
are read through the shared console-log cache (~/.mcp_coder/jenkins_logs). The
command line is in watch_cli; run it through tools/jenkins_watch.py with the
project venv, as jenkins_watch.sh does.

Label rule (labels.json), on the log label merged with a GitHub read of the
issue (--issue with --repo every 5 min; --issues for every entry every 2 min,
one issue-cache read per repo; per entry, not while that entry's own build
runs): closed -> done; ignore label or open native blocker -> your-turn; a
merged label -> done; several status labels -> your-turn; bot_pickup /
bot_busy and bots_follow_up labels keep watching; anything else -> your-turn,
after a "next: <commands>" line. Watching all builds, only a failure label in a
build's log ends the watch.

A bot label of an entry with a Jenkins listing (--issue with --repo, --issues
entries with a section) is checked after each read by the hub's rule
(check_label_mismatch, see watch_stuck): M1 (a busy label with no build of its
step running or queued, 3 min after the label was first seen, read after the
step's last build ended) and M3 (the step's build ended, the issue was read
after that, the label is still the step's dispatch / busy label) -> stuck. An
executor build waiting for an agent counts as the step's build queued. A
pickup label without a build prints "waiting: ..." once per change and never
ends the watch as stuck. Otherwise, while a label is known, the quiet limit is
IDLE_MINUTES (10) instead of --idle: a follow-up label is then your-turn
(--issue), a bot label of an entry without a listing stuck; an executor build
waiting for an agent restarts it.

--issues (list mode) / --epic N (epic mode, EVENT: lines): see watch_issues / watch_epic.

--since (not --issue) looks back once instead of the start check, at each
issue's newest build in the window: a bad status or a failure label ->
unresolved; else the watch goes on; running builds report when they finish.

The last line is the result:
    RESULT: your-turn <label>  the next step is a human's
    RESULT: done <label>       a merged label, "closed", or a merged PR (--issues)
    RESULT: stuck <label> (<reason>)  a bot label disagrees with its builds
                               (check_label_mismatch: M1 / M3); without a Jenkins
                               listing: unchanged for 10 min, no reason
    RESULT: problem            a build ended failure, unstable or aborted
    RESULT: stalled            a running build's log did not grow for --stall minutes
    RESULT: idle               no build ran for --idle minutes and no label holds
                               the watch (a waiting pickup label does not)
    RESULT: heartbeat          a build still runs (log growing) after --report minutes
    RESULT: jenkins-error      Jenkins failed every poll for 5 minutes
    RESULT: unresolved <n>     issues whose newest build in the --since window failed
    RESULT: unwatched          --issues: no entry has a section or is in the issue cache

Watching all builds, every RESULT: line ends with "; listed HH:MM:SS" (the last
successful listing); unresolved, problem, stalled, heartbeat and jenkins-error
name no build; your-turn names one, idle names the newest.

Exit codes: 0 for every result above except jenkins-error, which exits 3 like
any other Jenkins or configuration failure; 2 for bad arguments.

Usage (--repo is a coordinator section name, not owner/repo):
    python tools/jenkins_watch.py [--issue N [--repo NAME]] [--job PATH]
        [--interval SECONDS] [--idle MINUTES] [--stall MINUTES] [--report MINUTES]
        [--watch-only] [--output FILE] [--since MINUTES|HH:MM[:SS]]
    python tools/jenkins_watch.py --issues N|OWNER/REPO#N[,...] [--repo NAME]
        [--job PATH] [--interval SECONDS] [--idle MINUTES] [--stall MINUTES]
        [--report MINUTES] [--watch-only] [--output FILE] [--since MINUTES|HH:MM[:SS]]
    python tools/jenkins_watch.py --epic N [--issues OWNER/REPO#N[,...]] [--repo NAME]
        [--job PATH] [--interval SECONDS] [--idle MINUTES] [--stall MINUTES]
        [--report MINUTES] [--watch-only] [--output FILE] [--since MINUTES|HH:MM[:SS]]
    python tools/jenkins_watch.py --list [--issue N [--repo NAME]] [--job PATH]
    python tools/jenkins_watch.py --inspect BUILD_NUMBER... [--job PATH]
"""

import functools
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from mcp_coder.jenkins_operations import BuildInfo, JenkinsClient, JenkinsError
from mcp_coder.jenkins_operations.builds import build_end, changed_builds
from mcp_coder.jenkins_operations.console_log import current_status
from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_tools.watch_epic import (
    Epic,
    event_line,
    fresh,
    heartbeat_key,
    join_builds,
    no_news,
    rebuild,
    report,
    waiting_detail,
    waiting_key,
)
from mcp_coder.jenkins_tools.watch_issues import (
    LIST_READ_MINUTES,
    Entry,
    Repo,
    WatchList,
    entries_in,
    entry_of,
    found_names,
    missing_note,
    named,
    owners,
    single_repo,
    tag,
    unwatched,
)
from mcp_coder.jenkins_tools.watch_labels import (
    KEEP_WATCHING,
    GitHubCheck,
    GitHubReadError,
    Labels,
    decide,
    ignored_names,
    inspect_log,
    load_labels,
    next_commands,
    timeout_result,
)
from mcp_coder.jenkins_tools.watch_output import Options, describe
from mcp_coder.jenkins_tools.watch_prs import pr_decision
from mcp_coder.jenkins_tools.watch_since import LOOK_BACK_LIMIT, look_back
from mcp_coder.jenkins_tools.watch_stuck import stuck_check

PROBLEM_STATUSES = frozenset({"failure", "unstable", "aborted"})
# Give up after Jenkins failed every poll for this long, whatever the interval.
JENKINS_ERROR_MINUTES = 5
# Only the stall check downloads a running build's log; the client has no cheaper
# way to see its size. Every few minutes is plenty against a stall limit of an hour.
LOG_CHECK_MINUTES = 5
# Replaces --idle while the GitHub check works and a label is known: after this,
# a follow-up label is your-turn (--issue), and a bot label of an entry without
# a Jenkins listing is stuck. Bot labels of listed entries follow stuck_check.
IDLE_MINUTES = 10
# Read the issue this often while nothing runs; also the retry after a failed read.
GITHUB_READ_MINUTES = 5


def say(message: str) -> None:
    """Print a timestamped line; flushed so a background run's output file stays current."""
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


def watch(  # noqa: C901  # complexity baseline, #1879
    client: JenkinsClient,
    options: Options,
    sleep: Callable[[float], None] = time.sleep,
    now: Callable[[], float] = time.monotonic,
    github: GitHubCheck | None = None,
    utcnow: Callable[[], datetime] = lambda: datetime.now(UTC),
    issues: WatchList | None = None,
    log_cache: LogCache | None = None,
    epic: Epic | None = None,
) -> str:
    """Poll until a build ends badly, nothing runs for a while, or time runs out.

    Args:
        client: Jenkins client
        options: What to watch and for how long
        sleep: Sleep function, replaced in tests
        now: Monotonic clock in seconds, replaced in tests
        github: The issue's GitHub check; None to watch the logs only
        utcnow: Wall clock, timezone-aware, replaced in tests
        issues: --issues' entries and repos (list mode); None otherwise
        log_cache: Cache for the logs of finished builds (by the latest
            listing); None to download every log
        epic: --epic's state (epic mode: results about entries print EVENT:
            lines and the watch goes on); None otherwise

    Returns:
        The result, also printed as the last line; see the module docstring
    """
    # When the latest listing that was judged was asked for. Read before the call:
    # a build finishing during it ends after this, so a --since restart finds it.
    # Set only once the listing is judged: a listing dropped by a Jenkins error
    # must not move it, or a restart would skip the builds that listing held.
    listed: datetime | None = None
    # The Jenkins name pattern; epic mode changes it with the open candidates.
    pattern = options.pattern
    baseline = False  # the next listing follows a pattern change
    # The newest listing, stored before poll() inspects its changed builds, so
    # download() sees a build that just finished as finished.
    latest: list[BuildInfo] = []

    def list_builds(
        limit: int | None = None,
    ) -> tuple[list[BuildInfo], datetime | None]:
        """Return the builds and when they were asked for (None: not listed)."""
        nonlocal latest
        if unlisted:
            return [], None
        asked = utcnow()
        builds = client.get_recent_builds(
            limit=limit or options.limit, path=options.job, name_pattern=pattern
        )
        latest = builds
        return builds, asked

    def download(job_path: str, number: int) -> str:
        """Return a build's console log; a finished build's goes through the cache.

        Only a build with a result counts as finished: an "unknown" build
        (not building, no result yet) may still be writing its log.
        """
        if log_cache is None:
            return client.get_console_output(job_path, number)
        finished = any(
            b.job_path == job_path
            and b.number == number
            and b.status not in ("running", "unknown")
            for b in latest
        )
        return log_cache.get(job_path, number, finished, client.get_console_output)

    def running(builds: list[BuildInfo]) -> list[BuildInfo]:
        return [b for b in builds if b.status == "running"]

    def inspect(build: BuildInfo) -> str | None:
        saved_label: tuple[bool, str | None] = inspect_log(
            client,
            build.job_path,
            build.number,
            options.log_dir,
            build.display_name,
            fetch=download,
        )
        return saved_label[1]

    # The watched issues (none: all builds) and their GitHub repos. An --issue
    # entry and repo have the name "", so no output line names them; its prefix
    # is --repo.
    if issues is not None:
        entries, repos = issues
    else:
        entries = (
            [Entry("", options.issue, prefix=options.repo)]
            if options.issue is not None
            else []
        )
        repos = (
            [single_repo(github, entries[0])] if github is not None and entries else []
        )
    read_minutes = LIST_READ_MINUTES if issues is not None else GITHUB_READ_MINUTES

    def suffix() -> str:
        if options.issue is None and listed is not None:
            return f"; listed {listed.astimezone():%H:%M:%S}"
        return ""

    def show(line: str, before: str = "") -> None:
        if before:  # the next: line of a your-turn
            say(before)
        say(line + suffix())

    def ending(
        name: str, detail: str = "", hit: Iterable[Entry] = (), before: str = ""
    ) -> str:
        show(f"RESULT: {name}{named(hit)}{detail}", before)
        return name

    def result(
        name: str, detail: str = "", hit: Iterable[Entry] = (), before: str = ""
    ) -> str | None:
        # Epic mode: an EVENT: line per entry whose state was not reported yet;
        # None, as the watch goes on.
        hit = list(hit)
        if epic is None or not hit:
            return ending(name, detail, hit, before)
        for entry in report(epic, name, hit, newest):
            show(event_line(name, entry, detail), before)
        return None

    labels: Labels = load_labels()

    def finish(
        decision: tuple[str | None, str],
        status: list[str],
        ignored: list[str] | None = None,
        tail: str = "",
        entry: Entry | None = None,
    ) -> str | None:
        name, detail = decision
        if name is None:
            return None
        before = ""
        if name == "your-turn":
            commands = next_commands(labels, status, ignored)
            if commands is not None:
                before = f"{tag(entry.name) if entry else ''}next: {commands}"
        return result(name, f" {detail}{tail}", [entry] if entry else (), before)

    # The global timer (--idle, --report); each entry also has its own (stuck).
    start = last_active = now()
    for entry in entries:
        entry.last_active = start

    def touch(entry: Entry) -> None:
        nonlocal last_active
        entry.last_active = last_active = now()

    def owner_of(build: BuildInfo) -> Entry | None:
        if issues is not None:
            return entry_of(build, entries)
        # The one --issue entry owns every listed build: its pattern may be unanchored.
        return entries[0] if entries else None

    def newest(entry: Entry) -> int | None:  # in the latest listing
        return next((b.number for b in latest if owner_of(b) is entry), None)

    def mine(builds: list[BuildInfo]) -> list[BuildInfo]:
        """Drop the builds list mode ignores: those that map to no entry.

        Returns:
            The builds that belong to the watch
        """
        return [b for b in builds if issues is None or owner_of(b) is not None]

    def grouped(builds: list[BuildInfo]) -> dict[Entry | None, list[BuildInfo]]:
        by_owner: dict[Entry | None, list[BuildInfo]] = owners(mine(builds), owner_of)
        return by_owner

    def touch_running(builds: list[BuildInfo]) -> None:
        """Restart the timers of the owners of running builds; the global one always."""
        nonlocal last_active
        if running(builds):
            last_active = now()
        for owner in entries_in(map(owner_of, running(builds))):
            touch(owner)

    def read_repo(repo: Repo, skip: set[Entry]) -> None:
        """Read the repo's issues; entries in ``skip`` keep their last read."""
        repo.next_read = now() + read_minutes * 60
        try:
            reads = repo.read()
            readable = [e for e in repo.entries if e not in skip and not e.missing]
            notes = repo.prs(readable, reads, labels, now()) if repo.prs else []
        except GitHubReadError as e:
            if repo.ok:
                say(
                    f"{tag(repo.name)}GitHub check failed: {e}; watching the logs only, "
                    f"retrying every {read_minutes} min"
                )
            repo.ok = False
            return
        if not repo.ok:
            say(f"{tag(repo.name)}GitHub check works again")
        repo.ok = True
        for note in notes:
            say(note)
        for entry in repo.entries:
            if entry in skip or entry.missing:
                continue
            if issues is not None and reads.get(entry.issue) is None:
                say(missing_note(entry))
                entry.missing = True
                continue
            entry.last_read = reads.get(entry.issue)
            # Only a read current_status used (not lagging behind the log) and
            # without a status label counts; a lagging read, or one with a label,
            # resets the count.
            empty = current_status(entry.log_label, entry.log_end, entry.last_read)
            entry.empty_reads = entry.empty_reads + 1 if empty == [] else 0

    def check_labels(entry: Entry, label_only: bool = False) -> str | None:
        """Apply the label rule to the log label merged with the last GitHub read.

        With ``label_only`` the shown label is updated (and printed), not decided.

        Returns:
            The result when the rule ends the watch, else None
        """
        read = entry.last_read
        status = current_status(entry.log_label, entry.log_end, read)
        closed = bool(read and read.closed)
        ignored = ignored_names(labels, read)
        if status is None and not (closed or ignored):
            return None  # no label known
        if status == [] and entry.empty_reads < 2 and not (closed or ignored):
            return None  # a gap while the coordinator dispatches
        label_changed = status != entry.shown
        entry.shown = status
        status = status or []
        if label_changed:
            touch(entry)
            entry.status_first_seen_at = utcnow()
            entry.wait_reason = None
            say(f"{tag(entry.name)}label: {','.join(status) or 'none'}")
            if any(labels.workflow.get(s, {}).get("bots_follow_up") for s in status):
                say(f"{tag(entry.name)}PR created")
        if label_only:
            return None
        decision = decide(labels, status, closed, ignored)
        decision = pr_decision(labels, status, decision, entry.pr)
        return finish(decision, status, ignored, entry=entry)

    def on_finished(
        owner: Entry | None, pairs: list[tuple[BuildInfo, str | None]]
    ) -> str | None:
        """Take the log labels of one owner's finished builds (newest first).

        An entry only records its newest log label; check_labels decides.

        Returns:
            The result when a failure label ends an all-builds watch, else None
        """
        if owner is not None:
            labelled = next(((b, label) for b, label in pairs if label), None)
            if labelled is not None:
                owner.log_label, owner.log_end = labelled[1], build_end(labelled[0])
                # A build ending on the label it started on is no M3 mismatch.
                if owner.status_first_seen_at is not None and owner.log_end is not None:
                    owner.status_first_seen_at = max(
                        owner.status_first_seen_at, owner.log_end
                    )
            return None
        # All builds: builds of many issues; only a failure label needs a look.
        for build, label in pairs:
            if label is None:
                continue
            if labels.workflow.get(label, {}).get("failure"):
                return finish(
                    ("your-turn", label),
                    [label],
                    tail=f"; #{build.number} {build.display_name}",
                )
            say(f"label {label}: #{build.number} {build.display_name}")
        return None

    def stuck(entry: Entry, repo: Repo, builds: list[BuildInfo]) -> str | None:
        """Apply the shared stuck rule to a listed bot label; print a changed wait reason.

        Returns:
            The stuck result when M1 / M3 fires, else None
        """
        # An empty read awaiting its confirmation leaves a stale shown label.
        if (
            entry.missing
            or entry.prefix is None
            or not entry.shown
            or entry.empty_reads
        ):
            return None
        if labels.workflow.get(entry.shown[0], {}).get("category") not in KEEP_WATCHING:
            return None
        waiting = functools.partial(repo.waiting, client) if repo.waiting else None
        own = [b for b in builds if owner_of(b) is entry]
        found = stuck_check(entry, labels, own, utcnow(), waiting)
        reason = found.reason if found and found.kind == "waiting" else None
        if reason and reason != entry.wait_reason:
            say(f"{tag(entry.name)}{reason}")
        entry.wait_reason = reason
        if found is None or found.kind == "waiting":
            return None
        stuck_detail = f"{entry.shown[0]} ({found.reason})"
        return finish(("stuck", stuck_detail), entry.shown, entry=entry)

    def waiting_event(entry: Entry, current: list[BuildInfo]) -> None:
        """Epic mode: print a due waiting event, once per wait at a label."""
        key = waiting_key(entry, utcnow(), options.idle)
        if key is None:
            return
        try:
            job_builds = client.get_recent_builds(
                limit=options.limit, path=options.job, name_pattern=None
            )
        except JenkinsError:  # not a failed poll; the next check retries
            return
        if fresh(entry, key):
            counts = len(running(current)), len(running(job_builds))
            show(event_line("waiting", entry, waiting_detail(entry, *counts)))

    def apply_rebuild(start: bool = False) -> str | None:
        """Epic mode: rebuild the watched set, take its pattern, show the joined labels.

        Returns:
            "done" after printing RESULT: done <epic>, else None
        """
        nonlocal pattern, baseline
        if epic is None:
            return None
        found = rebuild(epic, entries, repos, labels, now())
        if found.note:
            say(found.note)
        if pattern is None or found.pattern.pattern != pattern.pattern:
            pattern, baseline = found.pattern, True
        for entry in found.joined:
            check_labels(entry, label_only=start and options.watch_only)
        return result("done", f" {epic.number}") if found.end else None

    # Per running build: log length at the last check, and when it last grew.
    log_growth: dict[tuple[str, int], tuple[int, float]] = {}
    next_log_check = now()
    stalled_seen: set[tuple[str, int]] = set()  # each stalled build reported once

    def stalled_builds(builds: list[BuildInfo]) -> list[BuildInfo]:
        """Return the newly stalled builds (outside epic mode: the first only)."""
        nonlocal next_log_check
        if now() < next_log_check:
            return []
        next_log_check = now() + LOG_CHECK_MINUTES * 60
        found: list[BuildInfo] = []
        for build in running(mine(builds)):
            key = (build.job_path, build.number)
            if key in stalled_seen:
                continue
            length = len(client.get_console_output(build.job_path, build.number))
            seen = log_growth.get(key)
            if seen is None or seen[0] != length:
                log_growth[key] = (length, now())
            elif now() - seen[1] >= options.stall * 60:
                stalled_seen.add(key)
                found.append(build)
                if epic is None:
                    break
        return found

    failing_since: float | None = None
    if epic is not None:  # also with --watch-only: the reads give the entries
        for repo in repos:
            read_repo(repo, skip=set())
        if ended := apply_rebuild(start=True):
            return ended
    # List mode without any entry's display-name prefix: GitHub labels only.
    unlisted = issues is not None and pattern is None
    previous, asked = list_builds(
        LOOK_BACK_LIMIT if options.since is not None else None
    )
    before, baseline = pattern, False  # listed with the start pattern already
    stalled_builds(previous)
    for build in running(previous):
        say(describe(build))
    if options.since is not None:
        looked = epic.open if epic is not None else entries
        lines, found = look_back(
            previous,
            options.since,
            utcnow(),
            download,
            labels,
            PROBLEM_STATUSES,
            {(e.prefix, str(e.issue)): e.name for e in looked if e.prefix},
        )
        for line in lines:
            say(line)
        listed = asked
        if found:
            names = found_names(lines, found) if issues is not None else [str(found)]
            if epic is not None:  # an event per entry; the watch goes on
                # No hit would print a RESULT: line, which ends the follower.
                if hit := [e for e in epic.open if e.name in names]:
                    result("unresolved", hit=hit)
            elif ended := result("unresolved", f" {','.join(names)}"):
                return ended
        start = last_active = now()  # --idle and --report count from here
        for entry in entries:
            entry.last_active = start
    else:
        listed = asked  # judged by the start check below, or the baseline
        problems: list[Entry | None] = []
        newest_of: list[tuple[Entry | None, BuildInfo, str | None]] = []
        if not options.watch_only:
            for owner, own in grouped(previous).items():
                if not own or running(own):
                    continue
                top = own[0]
                say(f"newest {describe(top)}")
                label = inspect(top)
                if top.status in PROBLEM_STATUSES:
                    problems.append(owner)
                else:
                    newest_of.append((owner, top, label))
        if problems and (ended := result("problem", hit=entries_in(problems))):
            return ended
        for owner, top, label in newest_of:
            ended = on_finished(owner, [(top, label)])
            if ended is not None:
                return ended
    for repo in repos:
        repo.next_read = start + read_minutes * 60
    if not options.watch_only:
        # Also without builds: the issue may wait for a human already.
        busy = set(entries_in(map(owner_of, running(previous))))
        for repo in repos:  # epic mode read them above
            if epic is None and any(e not in busy for e in repo.entries):
                read_repo(repo, skip=busy)
        for entry in entries:
            ended = check_labels(entry)
            if ended is not None:
                return ended
    target = pattern.pattern if pattern else "all builds"
    if unlisted:
        labelled = named(e for r in repos for e in r.entries)[1:]
        say(f"watching the GitHub labels of {labelled}; no Jenkins listing")
    else:
        say(
            f"watching {target} in {options.job or 'the whole server'}; {len(previous)} builds known"
        )

    def poll(  # noqa: C901  # complexity baseline, #1879
        current: list[BuildInfo], stalled: list[BuildInfo], asked: datetime | None
    ) -> str | None:
        """Report one poll's changes. Raises JenkinsError.

        Returns:
            The result when the poll ends the watch, else None
        """
        nonlocal previous, listed
        changed = changed_builds(previous, current)
        if epic is not None:
            join_builds(epic, entries, repos, changed, previous, now())
        finished: list[tuple[BuildInfo, str | None]] = []
        for build in changed:
            say(describe(build))
            if build.status != "running":
                finished.append((build, inspect(build)))
        previous, listed = current, asked
        bad = [b for b in mine(changed) if b.status in PROBLEM_STATUSES]
        if bad and (ended := result("problem", hit=entries_in(map(owner_of, bad)))):
            return ended
        by_build = {(b.job_path, b.number): label for b, label in finished}
        for owner, own in grouped([b for b, _ in finished]).items():
            pairs = [(b, by_build[(b.job_path, b.number)]) for b in own]
            ended = on_finished(owner, pairs)
            if ended is not None:
                return ended
        fin = set(entries_in(owner_of(b) for b, _ in finished))
        run = set(entries_in(map(owner_of, running(current))))
        for repo in repos:
            due = now() >= repo.next_read
            # Reads wait for running builds (their problem must win); epic mode's don't.
            retry = due and (
                epic is not None or any(e not in run for e in repo.entries)
            )
            if (fin.intersection(repo.entries) or retry) and (repo.ok or retry):
                read_repo(repo, skip=run - fin)
            # Also without a working GitHub check: the log label still counts.
            for entry in repo.entries:
                if entry in fin or (due and entry not in run):
                    ended = check_labels(entry)
                    if ended is None and repo.ok and entry not in run:
                        ended = stuck(entry, repo, current)
                        if ended is None and epic is not None:
                            waiting_event(entry, current)
                    if ended is not None:
                        return ended
        with_repo = {e for repo in repos for e in repo.entries}
        for entry in entries:
            if entry in fin and entry not in with_repo:
                ended = check_labels(entry)
                if ended is not None:
                    return ended
        for build in stalled:
            say(f"no new log output for {options.stall:g} min: {describe(build)}")
            inspect(build)
            if ended := result("stalled", hit=entries_in([owner_of(build)])):
                return ended
        touch_running(current)  # a build that just started restarts the timer
        for repo in repos:
            if not repo.ok:
                continue
            for entry in repo.entries:
                shown = entry.shown
                if (
                    not shown
                    or entry.missing
                    or now() - entry.last_active < IDLE_MINUTES * 60
                ):
                    continue
                workflow = labels.workflow.get(shown[0], {})
                # In list mode a created PR waits for its review: no timeout.
                if issues is not None and workflow.get("bots_follow_up"):
                    continue
                # A bot label of a listed entry is stuck_check's (stuck above).
                if (
                    entry.prefix is not None
                    and workflow.get("category") in KEEP_WATCHING
                ):
                    continue
                touch(entry)  # an agent wait, or epic mode's event: counts anew
                if repo.waiting is not None and repo.waiting(client):
                    say(
                        f"{tag(entry.name)}executor build waits for an agent; "
                        "timer restarted"
                    )
                elif ended := finish(
                    (timeout_result(labels, shown[0]), shown[0]), shown, entry=entry
                ):
                    return ended
        return apply_rebuild()  # after the current entries' events

    while True:
        # every entry: no section, not in the issue cache (epic mode: notes only)
        if epic is None and unwatched(entries):
            return ending("unwatched", hit=entries)
        if running(previous):
            touch_running(previous)
            if epic is None and now() - start >= options.report * 60:
                for build in running(previous):
                    say(f"still {describe(build)}")
                    inspect(build)
                return ending("heartbeat")
        # Epic mode: a heartbeat event per owned build and --report interval.
        for build in running(previous) if epic is not None else []:
            owner = owner_of(build)
            key = heartbeat_key(build, utcnow(), options.report)
            if owner is not None and key is not None and fresh(owner, key):
                say(f"still {describe(build)}")
                inspect(build)
                show(event_line("heartbeat", owner, ""))
        # While the GitHub check knows a label, the label timers apply instead;
        # a pickup label waiting for its build does not hold the watch. Epic
        # mode never goes idle: its waiting events are per entry.
        watched = epic is not None or any(
            r.ok and e.shown and not e.missing and not e.wait_reason
            for r in repos
            for e in r.entries
        )
        if not watched and now() - last_active >= options.idle * 60:
            return ending(
                "idle", f"; newest {describe(previous[0])}" if previous else ""
            )

        sleep(options.interval)
        try:
            current, asked = list_builds()
            if baseline:  # a new pattern: builds first seen are no news, unless new
                previous = previous + no_news(previous, current, before, listed)
            before, baseline = pattern, False
            stalled = stalled_builds(current)
            failing_since = None
            ended = poll(current, stalled, asked)
            if ended is not None:
                return ended
        except JenkinsError as e:
            # Printed at the first and the last failed poll only, so a short interval
            # doesn't fill the output.
            if failing_since is None:
                failing_since = now()
                say(f"Jenkins error: {e}")
            elif now() - failing_since >= JENKINS_ERROR_MINUTES * 60:
                say(f"Jenkins error: {e}")
                return ending("jenkins-error")
