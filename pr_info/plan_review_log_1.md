# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_4.md:51 — medium — The `waiting` repeat key `("waiting", entry.shown[0])` sits in `Entry.reported`, and that set lasts the whole run (summary.md:47; entries are reused when they rejoin). So if a sub-issue comes back later to the same pickup label (for example a retry label after a failure) and waits for capacity again, no second `waiting` event is printed. The skill's "nothing running → stop and report" rule then never fires for it. Fix: put the wait's start in the key, e.g. `("waiting", label, entry.status_first_seen_at)`.
pr_info/steps/step_4.md:52 — low — `fresh()` records the `waiting` key before the extra executor-job listing runs. If `get_recent_builds` raises `JenkinsError`, the poll is dropped but the key is already stored, so that `waiting` event is lost for good. Do the listing first and call `fresh()` only when the event is printed.
pr_info/steps/step_5.md:35 — low — In epic mode `result("unresolved", …)` returns `None`, but hook 2 doesn't say that the `--since` branch must then go on. It has to keep running (`start = last_active = now()`, reset the entries' timers) instead of today's `return result(...)`. Step 4's list of converted `return result(...)` call sites (step_4.md:41-43) also leaves this one out.
pr_info/steps/step_5.md:37 — low — The start `apply_rebuild()` sets `baseline = True` (the pattern goes from `None` to the candidates' pattern) before the start listing, and that listing already uses the new pattern. So the first main-loop listing is baselined for no reason, and a build that starts and fails in the first interval raises no `problem` and no join. Reset `baseline` after the start listing.
pr_info/steps/step_3.md:51 — low — `end` checks only the current `found` set, while the issue says "at least one candidate is known" (Scope 4). If the only children are `parent`-fallback ones (refs not fetched yet) and they all close and drop out of the cache at a full refresh, `found` becomes empty. The watch then prints the no-candidates note and runs forever instead of ending with `RESULT: done <epic>`. Count a candidate that is in `epic.known` but has left the cache as finished.
pr_info/steps/step_4.md:51 — low — `read_repo` in `watch.py` already has a local variable `fresh` (`fresh = [e for e in repo.entries …]`). Importing `watch_epic.fresh` at module level makes that local shadow the import (pylint W0621 at the step-7 / final gate). Rename the local or import the function under another name.
pr_info/steps/step_2.md:14 — low — The tests for the module `watch_epic.py` go to `test_watch_epic_candidates.py`, while `test_watch_epic.py` tests `watch()` in epic mode. That breaks the "test structure mirrors source structure" principle and the issue's "tests in a new `tests/jenkins_tools/test_watch_epic.py`" for the derivation. Put the pure-helper tests in `test_watch_epic.py` and the `watch()` epic-mode tests in a file named after `watch.py` (e.g. `test_watch_epic_mode.py`), or say in summary.md why they are split this way.
pr_info/steps/step_6.md:28 — low — Scope 6 asks for the `--help` texts to be updated, but only the `--repo` error message gets `--epic`. The `--repo` help ("the repo of bare N with --issues") and the `--watch-only` help don't mention epic mode.

**Decisions**:

tasks

- pr_info/steps/step_4.md:51 — change the `waiting` repeat key to include the start of the wait, e.g. `("waiting", label, entry.status_first_seen_at)`, so that a sub-issue that returns to the same pickup label and waits again gets a new `waiting` event. Note in summary.md that `Entry.reported` lasts the whole run, which is why the key needs this.
- pr_info/steps/step_4.md:52 — reorder the `waiting` path: run the extra executor-job listing (`get_recent_builds`) first, and call `fresh()` to record the key only once the event is actually printed. A `JenkinsError` that drops the poll must leave the key unstored.
- pr_info/steps/step_5.md:35 — state in hook 2 that in epic mode `result("unresolved", …)` returns `None` and the `--since` branch must keep running (`start = last_active = now()`, reset the entries' timers) instead of `return result(...)`. Add this call site to step 4's list of converted `return result(...)` call sites (step_4.md:41-43).
- pr_info/steps/step_5.md:37 — reset `baseline` after the start listing, so the first main-loop listing is not baselined again and a build that starts and fails in the first interval still raises `problem` and a join. Say which test covers this.
- pr_info/steps/step_3.md:51 — change the `end` condition so that a candidate in `epic.known` that has left the cache counts as finished. Then an epic whose only children are `parent`-fallback ones that closed and dropped out at a full refresh still ends with `RESULT: done <epic>` instead of running forever. Add a test for this case.
- pr_info/steps/step_4.md:51 — avoid the name clash with the local `fresh` in `read_repo` in `watch.py`: rename the local variable, or import `watch_epic.fresh` under another name, so pylint W0621 does not fire at the final gate.
- pr_info/steps/step_2.md:14 — put the tests for the pure `watch_epic.py` helpers in `tests/jenkins_tools/test_watch_epic.py`, as the issue asks. Put the `watch()` epic-mode tests in a file named after `watch.py` (e.g. `test_watch_epic_mode.py`), and update every step file and summary.md that refers to these test files.
- pr_info/steps/step_6.md:28 — add `--epic` to the `--help` texts of `--repo` and `--watch-only` as well (Scope 6), not only to the `--repo` error message.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
applied
