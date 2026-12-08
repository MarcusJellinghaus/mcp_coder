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

## Round 2 — 2026-12-08

**Findings**:

src/mcp_coder/jenkins_tools/watch.py:736 — low — After a pattern change, the baseline puts every build the listing shows for the first time into `previous`. That includes new builds of entries already watched, which the old pattern also matched. A build of a watched entry (or of a candidate) that starts and fails inside that one 15-s window raises no `problem` event and joins nothing. Only builds the old pattern did not match should count as already seen.
src/mcp_coder/jenkins_tools/watch.py:688 — low — Epic mode does not reset the idle timer after a timeout event. For an entry without a coordinator section sitting at a bot label (`timeout_result` → `stuck`), `repo.waiting(client)` therefore runs again on every 15-s poll for the rest of the run. Only the event itself is suppressed by `fresh`, not the extra Jenkins request.
src/mcp_coder/jenkins_tools/watch_epic.py:299 — low — `rebuild` joins entries after `read_repo` has already run `repo.prs` on that poll's read. A candidate joining at `status-10` has no PR check until the next due read, so its `done merged #<pr>` event comes one read interval (2 min) late.

**Decisions**:

tasks

- src/mcp_coder/jenkins_tools/watch.py:736 — when the baseline is rebuilt after a pattern change, put into `previous` only the builds the old pattern did not match. Builds of entries that were already watched (or of candidates), which the old pattern also matched, must still go through `problem` and join handling. Add a test: a build of an already-watched entry that first shows up and fails in the poll right after a pattern change still raises a `problem` event.
- src/mcp_coder/jenkins_tools/watch.py:688 — in epic mode, reset the idle timer of an entry once its timeout event (`timeout_result` → `stuck`) has been raised, as single-issue mode does. Then `repo.waiting(client)` stops running on every 15-s poll for an entry stuck at a bot label. Add a test: after a `stuck` event, the next polls make no further `waiting` call for that entry until its timer runs out again.

**Changes**:

applied
applied — one change from the literal wording: a build the old pattern matched still counts as already seen if it started before the previous listing. Without that, a narrower pattern would bring old builds back into the --limit window and raise problem again, which the issue rules out ("Any pattern change, not only a wider one"). Only matching builds that started after that listing go through problem and join. The logic is in watch_epic.no_news, with a table test. The watch test is in tests/jenkins_tools/test_watch_epic_polls.py.
applied — In poll(), touch(entry) now runs before repo.waiting(client) / finish(), so after a timeout event in epic mode the entry's timer starts again. In list and single mode the watch ends at that result, so nothing changes there. The test is in tests/jenkins_tools/test_watch_epic_polls.py, and run_epic got a waiting parameter. With either fix reverted, its new test fails. With both fixes in, all unit tests pass (11541 passed, 11 skipped), and mypy, ruff, vulture and the file-size check are clean (watch.py stays at 750 lines).

## Round 3 — 2026-12-08

**Findings**:

`src/mcp_coder/jenkins_tools/watch_epic.py:197` — medium — An entry keeps the same `Entry` for the whole run, and `_join` does not reset its `entry.pr`. `check_prs` clears only `verdict`, `pending` and `failing` when the entry is off `status-10`; the remembered PR `number` and `branch` stay. So if the old PR was closed unmerged and a new PR is opened on the same branch, the rejoined entry at `status-10` re-reads the old PR in `watch_prs._verdict`. That prints a false `EVENT: your-turn <entry> status-10 (PR #<old> closed)`, the entry leaves, and the merge of the new PR is never reported (the entry is not watched at `status-10` again). This only happens in epic mode, because list mode ends at the first result. Fix: reset `entry.pr = PrState()` in `_join`, or when a left entry rejoins.

**Decisions**:

dismiss

**Changes**:

dismiss
