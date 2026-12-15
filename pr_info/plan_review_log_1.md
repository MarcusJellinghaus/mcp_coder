# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

pr_info/steps/step_6.md:128 — high — WC-11 and WC-14 expect build lines (`running  #7 …`, `success  #7 …`), but step 7 adds those (`build_lines` in `watch/builds.py`, status remembered per `(job_path, number)`). Step 6 lists no `builds.py`, so its own scenario tests cannot pass. Fix: move the build lines into step 6, or move WC-11 and WC-14 to step 7.
pr_info/steps/step_6.md:128 — high — WC-04 and WC-05 are mode `all`. They need rules that only step 9 plans: filtering rows by `options.repos`, the `idle; newest <build line>` detail and `; listed HH:MM:SS` on every result. `; listed` only becomes a planned switch (`_listed`) in step 10. Step 6 cannot be green with these tests. Fix: move WC-04 and WC-05 to step 9.
pr_info/steps/step_11.md:34 — high — The epic's own key is never watched. Step 11 sets the keys to sub-issues plus `--issues` extras, and step 6 (`step_6.md:84`) calls `set_keys(entries)`, which is `set_keys([])` for `--epic 40` alone. `set_keys([])` is all-builds mode. `IssueCacheSource` fetches closed issues only when they are watched, so a closed epic leaves `snapshot.issues` and WC-81 (`RESULT: done 40`) can't be detected. Also, the epic's repo is shown only if a child is in it. Fix: include the epic key in `set_keys` from the start and in every key set returned by step 11.
pr_info/steps/step_6.md:92 — medium — In one step the algorithm prints GitHub `label:` lines before the start-check `newest` lines. WC-01, WC-02 and WC-68 require `newest …` before `label:`, and WC-14 and WC-49 put build lines before `label:` lines. Fix: state the order within one step as build lines and start-check lines, then label lines, then results, and check it against WC-13, where `label:` comes before `Jenkins error:`.
pr_info/steps/step_7.md:68 — medium — Step 7 is too large for one commit: about 26 scenarios across five concerns (build lines and saved failed-build logs, stalled, heartbeat, stuck/waiting from `MISMATCH`, label results with the `status-10` `IDLE_MINUTES` timer). Fix: split it into two steps, e.g. builds/logs/stalled/heartbeat, then labels/stuck/waiting.
pr_info/steps/step_10.md:18 — low — `_listed()` is introduced in step 10, but step 9's mode-`all` results already need `; listed`. Fix: introduce the switch where it is first needed (step 9) and have step 10 only extend it to mode `issues`.
pr_info/steps/step_6.md:53 — low — The not-in-cache stderr line names the entry, but in mode `issue` `Entry.name` is `""`, which would print `: not in the issue cache`. Fix: specify a fallback name for the nameless entry (e.g. `owner/repo#43`).
pr_info/steps/step_6.md:119 — low — The harness has no sessions source (only Jenkins, IssueCache and a `pr_health` `FakeSource`). WC-91 in step 7 needs a live session in the snapshot to show that `WHOSE_TURN` ignores it. Fix: add a fake `sessions` source to the harness.
pr_info/steps/step_8.md:72 — low — WC-39 runs with `run_watch` patched, so only the repo resolution is tested. The scenario's output lines (`label:`, `next:`, `RESULT: your-turn …`) are never asserted, so "every contract scenario has a passing test" is met only in part. Fix: let the WC-39 test check those lines, or add a matching engine-side scenario in step 7.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 128), move scenarios WC-11 and WC-14 out of step 6 and into step 7. Step 7 introduces the build lines (`build_lines` in `watch/builds.py`, status per `(job_path, number)`) that these scenarios need.
- In pr_info/steps/step_6.md (around line 128), move scenarios WC-04 and WC-05 (mode `all`) out of step 6 and into step 9. Step 9 plans the repo filtering by `options.repos`, the `idle; newest <build line>` detail and the `; listed HH:MM:SS` suffix.
- Make the epic's own key always watched. In pr_info/steps/step_6.md (around line 84), change the `set_keys` call so it includes the epic key for `--epic` (no more `set_keys([])` for `--epic 40` alone). In pr_info/steps/step_11.md (around line 34), include the epic key in every key set step 11 builds. This lets `IssueCacheSource` fetch a closed epic (WC-81 `RESULT: done 40`) and shows the epic's repo even when no child is in it.
- In pr_info/steps/step_6.md (around line 92), state the output order within one step: build lines and start-check `newest` lines first, then `label:` lines, then results. Check this order against WC-01, WC-02, WC-68, WC-14, WC-49 and WC-13 (where `label:` comes before `Jenkins error:`), and adjust the wording so it matches all of them.
- Introduce the `_listed()` switch in pr_info/steps/step_9.md, where mode-`all` results first need `; listed`. Change pr_info/steps/step_10.md (around line 18) so step 10 only extends it to mode `issues`.
- In pr_info/steps/step_6.md (around line 53), specify a fallback display name for the not-in-cache stderr line when `Entry.name` is empty (mode `issue`), e.g. `owner/repo#43`, so the line never reads `: not in the issue cache`.
- In pr_info/steps/step_6.md (around line 119), add a fake `sessions` source to the test harness. WC-91 in step 7 needs it to put a live session in the snapshot and show that `WHOSE_TURN` ignores it.
- In pr_info/steps/step_8.md (around line 72), make the WC-39 test also assert the scenario's output lines (`label:`, `next:`, `RESULT: your-turn …`), or add a matching engine-side WC-39 scenario test in step 7.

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

## Round 2 — 2026-12-15

**Findings**:

pr_info/steps/step_6.md:108 — high — The start gate opens only when "every watched repo has last_fetched or error". When `IssueCacheSource` fails as a whole (it raises), the engine calls `mark_error` and sets `SourceState.last_error`, but it leaves `RepoState.last_fetched` and `RepoState.error` at `None`. So under WC-15 (a step 6 test) and WC-65 the gate never opens, no `watching` line prints and the watch never reaches `idle`. Fix: also count `snapshot.sources["issue_cache"].last_error` (a run that failed) as the first issue-cache result.
pr_info/steps/step_6.md:82 — high — The Jenkins state comes only from `EXECUTORS` ("with error → failure; with a value → good"). When the first poll fails there is no `EXECUTORS` fact yet: `mark_error` only marks facts the source already published. WC-13 (a step 6 test, Jenkins fails from the first poll) then gets no `Jenkins error:` line and never ends with `jenkins-error`. Fix: treat a missing `EXECUTORS` fact together with `snapshot.sources["jenkins"].last_error` as a failure, and take the `<error>` text from there.
pr_info/steps/step_6.md:58 — medium — `Watch(options, *, log_cache, labels)` gets no `RepoRegistry`, and `HubSnapshot` does not carry one. `Watch` needs it for `build_issue` (`<n> builds known` at step_6.md:127, build lines in step 7, `registry_key` in step 9). It also needs it to map an `Entry.key` (full name) to the `snapshot.repos[<section>]` name for the gate, repo-error lines and `<section> #<issue>` names. Fix: pass the registry the engine uses (the same provider as `build_watch_engine`) into `Watch`.
pr_info/steps/step_6.md:133 — medium — The harness patches only `build_cached_issues_by_repo`. `IssueCacheSource.poll` also calls `get_authenticated_username()` (a real GitHub call, and it sets `ME`, which the active selector and WC-89/WC-90 depend on) and `load_sessions_strict()`. It also stamps `last_fetched` with `get_issue_cache_last_checked(...) or datetime.now(UTC)`, which is wall-clock time and not the `FakeClock`. New-read detection, M1 grace (`issue_read_at`) and label timers would then mix real and fake time. Fix: use the existing `g2` / `G2` fakes for all four functions, with `last_checked` returning the fake clock's time and advancing on each scripted read.
pr_info/steps/step_9.md:37 — medium — WC-95 needs mode `all` to end with `your-turn status-06f:implementing-failed; #11 …` from the GitHub label read at start, not from a log label. Step 9 only gives the log-label rule (WC-42). It does not say which issues' GitHub labels mode `all` checks, or that a cached `failure: true` status label (`StatusInfo.failure`) ends the watch with the newest build named. Fix: state the rule and its data source (`snapshot.issues` of the look-back's checked issues, or rows of `options.repos`).
pr_info/steps/step_11.md:41 — low — WC-78 prints the `EVENT: unresolved` lines before the `watching` line. That differs from step 6's slot order, which puts `watching` (slot 6) before results and events (slot 7). Step 11 does not mention the exception. Fix: state that in epic mode with `--since`, the `EVENT: unresolved` lines come before `watching …`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 108), change the start-gate rule so a failed `IssueCacheSource` run counts as the first issue-cache result. The gate opens when every watched repo has `last_fetched` or `error`, OR when `snapshot.sources["issue_cache"].last_error` is set. Then WC-15 and WC-65 print `watching` and can reach `idle`.
- In pr_info/steps/step_6.md (around line 82), change the Jenkins-state rule so a missing `EXECUTORS` fact together with `snapshot.sources["jenkins"].last_error` counts as a failure. Take the `<error>` text for the `Jenkins error:` line from that `last_error`, so WC-13 (Jenkins fails from the first poll) prints the error line and ends with `jenkins-error`.
- In pr_info/steps/step_6.md (around line 58), add the `RepoRegistry` to the `Watch` constructor. Pass the same registry provider `build_watch_engine` uses. Note its uses: `build_issue` (`<n> builds known`, step 7 build lines, step 9 `registry_key`) and mapping `Entry.key` to the `snapshot.repos[<section>]` name for the gate, repo-error lines and `<section> #<issue>` names.
- In pr_info/steps/step_6.md (around line 133), extend the harness to fake all four functions `IssueCacheSource.poll` calls: `build_cached_issues_by_repo`, `get_authenticated_username` (sets `ME`), `load_sessions_strict` and `get_issue_cache_last_checked`. Use the existing `g2`/`G2` fakes. `last_checked` returns the `FakeClock` time and advances on each scripted read, so no real GitHub call or wall-clock time is used.
- In pr_info/steps/step_9.md (around line 37), state the rule WC-95 needs. Name which issues' GitHub labels mode `all` checks and the data source (the look-back's checked issues in `snapshot.issues`, or rows of `options.repos`). State that a cached status label with `StatusInfo.failure` true ends the watch with `your-turn <label>; #<n> …` and names the newest build.
- In pr_info/steps/step_11.md (around line 41), state the exception to step 6's slot order: in epic mode with `--since`, the `EVENT: unresolved` lines print before the `watching …` line, as WC-78 expects.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

pr_info/steps/step_6.md:114 — high — The plan never defines what `--watch-only` does. `WatchOptions.watch_only` is declared and then never used in steps 6–11. Step 6 tests WC-03 (mode `issue`, `--watch-only`), which expects `watching 43; 1 builds known` before the `label:` line, and the `your-turn` result only from an issue read after start. Step 6's gate and slot order give the opposite: the gate waits for the first issue read, `label:` lines print before `watching`, and label results can fire at start. WC-05 (step 9: no `newest` line, `idle` instead of `problem`) and WC-80 (step 11: `label:` before `watching`, events only after a read after start) also depend on the missing rule. Fix: state the `--watch-only` rule in step 6, using `jenkins_tools/watch.py` lines 495, 569 and 588 as the reference. It skips the start check (no `newest` lines, no start-check result). It decides no label result from the read at start. In modes `issue`/`issues`, that read's labels are not recorded as printed, so the first read after start prints `label:` and decides. Then reference the same rule from steps 9 and 11.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 114), define the `--watch-only` rule (`WatchOptions.watch_only`), using `jenkins_tools/watch.py` lines 495, 569 and 588 as the reference. (1) It skips the start check: no `newest` lines and no start-check result. (2) It decides no label result from the issue read at start. (3) In modes `issue`/`issues`, the labels of that first read are not recorded as printed, so the first read after start prints `label:` and decides the result. Check that this gives WC-03's expected order: `watching 43; 1 builds known` before `label:`, and `your-turn` only from a read after start. Then reference the same rule from pr_info/steps/step_9.md for WC-05 (no `newest` line, `idle` instead of `problem`) and from pr_info/steps/step_11.md for WC-80 (`label:` before `watching`, events only after a read after start).

**Changes**:

applied
applied

## Round 4 — 2026-12-15

**Findings**:

`pr_info/steps/step_8.md:44` — high — For WC-17, a section with no `repo_url` can never get its "missing part" error. `execute_watch` resolves entries (step 2, `resolve_repo_section`) before the registry config check (step 3). `resolve_repo_section` skips sections without `repo_url` (`utils/repo_config.py:201`). So `--repo other` raises `RepoSectionNotFoundError` ("No coordinator section matches --repo 'other' …"), exits 2 at step 2, and the stderr line never names `repo_url` missing. The planned test "WC-17 (each missing part)" therefore can't pass, and this contradicts `summary.md:56` ("the WC-17 'missing part' text comes from the registry"). The same path covers WC-70's "`--repo` naming a section without `repo_url`" (`--repo <name>: …`). Fix: when resolution of a section name fails, look the name up in `registry.errors` first and report `<section>: <error>` (e.g. `repo_url missing`). Alternatively, run the registry check for a named `--repo` section before `resolve_repo_section`.

**Decisions**:

tasks

- In pr_info/steps/step_8.md (around line 44), change the order in `execute_watch` so that a named `--repo` section is checked against the registry before it is resolved. When `resolve_repo_section` fails for a section name, first look the name up in `registry.errors` and report `<section>: <error>` (e.g. `repo_url missing`) on stderr. Only raise `RepoSectionNotFoundError` when the registry has no error for that name. Check that this lets the WC-17 "each missing part" test and WC-70's `--repo` case for a section without `repo_url` pass, and that it matches `summary.md:56`.

**Changes**:

applied
applied

## Round 5 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
