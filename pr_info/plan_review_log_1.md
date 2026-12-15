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
