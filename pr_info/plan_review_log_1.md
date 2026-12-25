# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

pr_info/steps/step_1.md:67 — high — Test 1 advances only 1 min after `set_issue(43, [])`, but the issue-cache source reads every 70 s (`IssueCacheSource.interval`). The no-label read may never happen, so the test passes on today's code too and never covers the label-gap race. Wait until the gap read is seen (e.g. `wait_for("43 label: none")`), then set the bot label, and require the test to fail before the change.

pr_info/steps/step_1.md:71 — medium — Test 2 has the same gap: nothing makes sure a read sees "44 closed, 43 `blocked_by_open=1`" before 43 moves to `blocked_by_open=0`. Add a wait for that read (e.g. `EVENT: done 44` or the `44 label:` line) so the blocker-lag race is really covered.

pr_info/steps/step_1.md:74 — low — Test 3 freezes the cache clock "once the start gate opened". It only holds if the first nothing-left step is the `watching` step itself. If nothing-left first shows on an earlier `_before_start` step, the frozen `last_fetched` is newer than that first sighting, and the event comes after 2 min. Freeze before the first nothing-left step, or assert that both happen on the same step.

pr_info/steps/step_3.md:18 — medium — The issue says "`/epic_run` uses this option". The plan adds the flag only to the epic-mode Start step 6. The list-mode watcher (`watch_list_mode.md`, "Watch list", which also starts through `/jenkins_watch` step 1) still arms the Monitor without `--important-only`. Either add it there, or state that list mode is out of scope on purpose.

pr_info/steps/step_2.md:89 — low — The `NOISE` contract test runs only the WC-71 scenario. That checks the `running`, `label:` and quiet lines against real watcher output, but not the epic `<entry> waiting:` line or the heartbeat `still <build>` line. The claim at step_2.md:92 that the test "keeps `NOISE` matching the formatters' real lines" is only partly true. Add a scenario that prints those two lines, or narrow the claim.

pr_info/steps/step_2.md:100 — low — The watch-contract follower paragraph (`docs/hub/watch-contract.md:187`) says "Both skills parse the `RESULT:`, `EVENT:`, `label:`, `next:`, `waiting:` and `note:` lines". Once `/epic_run` follows with `--important-only`, it no longer gets `label:` / `waiting:` lines. The planned doc edit should correct that sentence too.

**Decisions**:

tasks

- pr_info/steps/step_1.md:67 (Test 1): after `set_issue(43, [])`, wait until the issue-cache read of the gap is seen (e.g. `wait_for("43 label: none")`) instead of advancing only 1 min, then set the bot label. State that the test must fail on the code before the change.
- pr_info/steps/step_1.md:71 (Test 2): add a wait for a read that sees 44 closed while 43 still has `blocked_by_open=1` (e.g. `EVENT: done 44` or the `44 label:` line) before moving 43 to `blocked_by_open=0`, so the blocker-lag race is really exercised.
- pr_info/steps/step_1.md:74 (Test 3): freeze the cache clock before the first nothing-left step, not 'once the start gate opened'. Otherwise, assert that the first nothing-left sighting and the `watching` step are the same step, so the 2-min timing holds.
- pr_info/steps/step_3.md:18: add `--important-only` to the list-mode watcher too (`watch_list_mode.md`, 'Watch list', where it arms the Monitor via `/jenkins_watch` step 1), so all `/epic_run` modes use the option as the issue requires.
- pr_info/steps/step_2.md:89-92: extend the `NOISE` contract test with a scenario whose real watcher output includes the epic `<entry> waiting:` line and the heartbeat `still <build>` line, so the claim that the test keeps `NOISE` matching the formatters' real lines holds for every noise pattern.
- pr_info/steps/step_2.md:100: include in the planned `docs/hub/watch-contract.md` edit a fix to the follower paragraph (~line 187). It currently says both skills parse `label:` and `waiting:` lines. State that `/epic_run`, which follows with `--important-only`, does not receive them.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-25

**Findings**:

`pr_info/steps/step_2.md:89` — medium — The expected filtered output of the WC-71 contract test lists the `success` build line before `watching 43; 1 builds known`. The real WC-71 output prints `watching 43; 1 builds known` first, then the `success` line (see `test_wc71_log_label_then_read_gives_an_event`), so an exact-equality assertion written as specified fails. The order should be: `watching`, `success` line, `43 next:`, `your-turn`, `nothing-left`.
`pr_info/steps/step_3.md:25` — low — `watch_list_mode.md:3` says `/jenkins_watch`'s watcher mechanics, including the Monitor, "apply unchanged" in list mode. Once list mode arms its Monitor with `--important-only`, that sentence contradicts the new rule. The planned edit should also qualify that line: the Monitor command differs.

**Decisions**:

tasks

- pr_info/steps/step_2.md:89: reorder the expected filtered output of the WC-71 contract test to match the real watcher output (as in `test_wc71_log_label_then_read_gives_an_event`): `watching 43; 1 builds known`, then the `success` build line, then `43 next:`, `your-turn`, `nothing-left`.
- pr_info/steps/step_3.md:25: extend the planned `watch_list_mode.md` edit to also qualify line 3 ('watcher mechanics, including the Monitor, apply unchanged'), noting that list mode arms the Monitor with `--important-only`.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-25

**Findings**:

`pr_info/steps/step_1.md:67` — high — Test 1 waits for `43 label: none`, but the watcher prints that line only on the second read in a row without a status label (the gap rule tested by WC-19). So the wait returns at the second gap read, about 70 s after the first one. The next read is due about 140 s after the first one. At 120 s, the gap has held for 2 minutes and a newer read (the second one) still shows the gap, so the new code correctly sends `nothing-left` and the test fails after the change. Fix: detect the first gap read without that line, e.g. wait until `harness.watch._nothing_left_since is not None`, or until the cache's `last_fetched` passes the moment of `set_issue(43, [])`. Then set the bot label.

**Decisions**:

tasks

- pr_info/steps/step_1.md:67 (Test 1): stop waiting for `43 label: none`. That line only prints on the second gap read in a row, so by then the gap has lasted about 2 minutes and the new code correctly sends `nothing-left`, which makes the test fail. Detect the first gap read directly instead (e.g. wait until `harness.watch._nothing_left_since is not None`, or until the issue cache's `last_fetched` is later than the `set_issue(43, [])` time), then set the bot label.

**Changes**:

applied
applied

## Round 4 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
