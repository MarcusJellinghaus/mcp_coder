# review-implementation review log 1

## Round 1 — 2026-12-01

**Findings**:

`tools/jenkins_watch_issues.py:258` — low — With no GitHub token, `setup_issues` returns no repos, but any entry without a `[coordinator.repos.*]` section still gets the "watching its GitHub labels only" note. Nothing watches that entry, so a run with only such entries prints "watching the GitHub labels of …; no Jenkins listing" (`tools/jenkins_watch.py:455`) and can only end in `idle`. The notes and the start line contradict what actually runs.
`tools/jenkins_watch.py:524` — low — No list-mode test covers the waiting-build path. Nothing checks the per-entry `touch` or the entry-prefixed "executor build waits for an agent; timer restarted" line. `tests/tools/test_jenkins_watch_list.py` always builds `Repo(..., waiting=None, ...)`.

**Decisions**:

tasks

- In tools/jenkins_watch_issues.py around line 258 (setup_issues): when no GitHub token is available and no repos are returned, do not emit the "watching its GitHub labels only" note for entries without a [coordinator.repos.*] section. Instead, emit a note that says the entry is not watched (no Jenkins section and no GitHub token). Make sure the start line in tools/jenkins_watch.py (~line 455) does not claim to watch GitHub labels for entries that nothing watches. If no entry is actually watched, fail fast with a clear message instead of running until `idle`. Add or adjust a test for the no-token case.
- Add a list-mode test in tests/tools/test_jenkins_watch_list.py for the waiting-build path (tools/jenkins_watch.py ~line 524). Build a Repo with a non-None `waiting` value. Assert that the per-entry `touch` happens (timer restarted for that entry) and that the entry-prefixed "executor build waits for an agent; timer restarted" line is printed.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-01

**Findings**:

`tools/jenkins_watch.py:318` — low — In list mode, an entry with no `[coordinator.repos.*]` section that is also missing from the issue cache gets the note "not in the issue cache; watching its build logs only". That entry has no build listing, so nothing watches it after the note. The note is wrong, and the entry is silently left out until the run ends in `idle`. This is the same note-versus-reality mismatch that round 1 fixed for the no-token case.

**Decisions**:

tasks

- In tools/jenkins_watch.py around line 318 (list mode): if an entry has no [coordinator.repos.*] section and is also missing from the issue cache, do not print "not in the issue cache; watching its build logs only". Nothing watches that entry, so print a note saying it is not watched (no Jenkins section and not in the issue cache). Use the same handling as the round-1 no-token fix: if no entry ends up watched, fail fast with a clear message instead of running until `idle`. Add a test for this case.

**Changes**:

applied
applied

## Round 3 — 2026-12-01

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
