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

## Round 2 — 2026-12-08

**Findings**:

pr_info/steps/summary.md:105 — medium — `watch.py` is already 647 lines, and steps 4–5 add about 110–120 more: `suffix`/`event`/`newest`, five converted `return result(...)` sites, `stalled_build` returning a list, per-entry `heartbeat`, the `waiting` block with its extra listing, `apply_rebuild`, `pattern`/`baseline`, six hooks and the docstring section. That goes past the 750-line limit, and the only fallback (moving the ~10-line docstring section) does not bring it back under. The issue's "File sizes" constraint also puts event mode in `watch_epic.py`. Fix: from step 4 on, move the `heartbeat`/`waiting` decisions (due check, repeat key, detail text) into pure helpers in `watch_epic.py`, so `watch.py` keeps only the calls.
pr_info/steps/step_4.md:58 — medium — A `JenkinsError` from the `waiting` extra listing escapes `poll()` after `previous, listed = current, asked` has already run. That drops the rest of the poll: later entries' `check_labels`/`stuck`, the `stalled` report for a build `stalled_build` has already recorded as reported (lost for good), the `IDLE_MINUTES` block and `apply_rebuild()`. It also counts as a failed poll for `jenkins-error`. Fix: catch `JenkinsError` around the extra listing only, skip the event and leave the key unstored, so the poll goes on.
pr_info/steps/step_4.md:28 — low — `event()` adds to `epic.left` only when the event prints. Suppose an entry leaves after `your-turn`, rejoins, and returns to the same human label with no new build. The key matches, the event is suppressed, the entry never leaves, and it stays watched at a human label. Fix: in `result()`'s epic branch, add `your-turn`/`done` entries to `epic.left` whether or not `fresh()` passes.
pr_info/steps/step_5.md:31 — low — The start `apply_rebuild()` runs `check_labels` on joined entries even with `--watch-only`. A joined entry with an ignore label or an open native blocker then prints `EVENT: your-turn` at start, but Scope 2 says `--watch-only` skips the start label `your-turn`. Fix: under `--watch-only`, set `shown` at start without deciding (or skip the decision), and add a test.

**Decisions**:

tasks

- pr_info/steps/summary.md:105 and steps 4–5 — keep `watch.py` under the 750-line limit. Move the `heartbeat`/`waiting` decisions (due check, repeat key, detail text) and the other event-mode logic into pure helpers in `watch_epic.py`, as the issue's File sizes constraint asks, so `watch.py` keeps only the calls. Update the step files and summary.md with the new split and the expected line counts, and add helper tests to `test_watch_epic.py`.
- pr_info/steps/step_4.md:58 — wrap only the `waiting` extra executor-job listing in a `try/except JenkinsError`. On error, skip the `waiting` event, leave the key unstored and let the poll go on (later entries' `check_labels`/`stuck`, the `stalled` report, the `IDLE_MINUTES` block, `apply_rebuild()`). It must not count as a failed poll for `jenkins-error`. Add a test.
- pr_info/steps/step_4.md:28 — in the epic branch of `result()`, add `your-turn`/`done` entries to `epic.left` whether or not `fresh()` suppresses the printed event. Then a rejoined entry that returns to the same human label still leaves the watch. Add a test.
- pr_info/steps/step_5.md:31 — under `--watch-only`, make the start `apply_rebuild()` set `shown` on joined entries without running the `check_labels` decision, so no start `your-turn` is printed (Scope 2). Add a test for a joined entry with an ignore label or an open blocker under `--watch-only`.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
