# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

src/mcp_coder/jenkins_tools/watch.py:560 — low — In epic mode the `--since` branch throws away the return value of `result("unresolved", hit=[...])`. If no entry in `epic.open` matches `names`, `hit` is empty and `result()` falls through to `ending()`. That prints `RESULT: unresolved`, but the watch keeps running. The follower stops at any `RESULT:` line, so the watcher would go on with no Monitor attached. Fix: call `result()` only when `hit` is non-empty, or ignore unmatched names.
src/mcp_coder/jenkins_tools/watch_epic.py:349 — low — `join_builds` joins on every build in `changed_builds`, which includes status changes of builds already listed (running → finished). Scope 2 says a candidate joins on a new build. As written, an old build of a candidate that already left finishing in the listing rejoins that candidate, which can then trigger another `problem` or `your-turn` check. Fix: join only on builds whose `(job_path, number)` is not in `previous`.

**Decisions**:

tasks

- src/mcp_coder/jenkins_tools/watch.py:560 — in the epic-mode `--since` branch, call `result("unresolved", hit=[...])` only when `hit` is non-empty. When no `--since` name matches an entry in `epic.open`, skip it without printing a `RESULT:` line, so the watch never prints `RESULT:` and keeps running. Add a test: `--since` names that match no open epic issue must produce no `RESULT:` line, and the watch must go on.
- src/mcp_coder/jenkins_tools/watch_epic.py:349 — make `join_builds` join a candidate only on new builds, i.e. builds in `changed_builds` whose `(job_path, number)` is not in `previous`. A status change of a build already listed (running → finished) must not bring a candidate back. Add a test: a status change on an already-listed build of a candidate that has left must not rejoin it or start another `problem`/`your-turn` check.

**Changes**:

applied
applied
applied
