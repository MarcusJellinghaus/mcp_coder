# review-plan review log 1

## Round 1 — 2026-11-30

**Findings**:

`pr_info/steps/step_6.md:97` — high — `logging.disable(logging.ERROR)` in `main()` affects the whole process. Existing tests call `main()` in watch mode (`test_every_watch_result_exits_0`, `test_default_interval_is_15_seconds`, `test_jenkins_error_result_exits_3`), and so do the new wiring tests. After any of them runs, WARNING and ERROR logging stays off for every later test on the same xdist worker, so tests that check those logs with caplog fail depending on test order. No conftest resets it. Move the call into the `if __name__ == "__main__":` block, or have the tests restore it with `logging.disable(logging.NOTSET)`, and say which one the step uses.
`pr_info/steps/step_6.md:83` — medium — The 10-min timer check runs inside the `try` right after `list_builds()`. That is before `changed` is processed and before `last_active` is updated from builds that just started. A build that starts in that same poll can therefore end the watch with `stuck` or `your-turn`. Run the timer check after processing `changed` and `previous = current`, and update `last_active` when `current` has running builds first. Add a test: a build starts in the poll where the timer would fire, and the watch keeps going.
`pr_info/steps/step_6.md:88` — medium — `if`/`elif` joins the GitHub timer, which moves into the `try`, with the `--idle` check, which "replaces the idle check at the top of the loop". The step doesn't say where the `--idle` branch ends up. If it moves into the `try` too, `idle` can no longer fire during a Jenkins outage, and existing idle timing tests change by one poll. State that the `--idle` check stays at the top of the loop and only the GitHub timer moves.
`pr_info/steps/step_6.md:54` — medium — `empty_reads` counts every good read that has no status label, including reads that don't pass the `updated_at` guard (their labels are not used). The issue requires two consecutive good reads that pass the `updated_at` check. A lagging read during the dispatch gap followed by one passing read gives `your-turn none` too early. Count only reads where `current_status` took the read's labels, and add that case to the "in one read only" test.
`pr_info/steps/step_6.md:100` — medium — After `main` passes `github=github` to `watch`, the existing fakes in `tests/tools/test_jenkins_watch.py` (`lambda *_: result`, `lambda *_: "jenkins-error"`, `fake_watch(_, options)`) fail with TypeError on the unexpected keyword. The step's test list for that file doesn't include updating them.
`pr_info/steps/step_6.md:76` — low — "after any build finishes, if github_ok: read, then check_labels()" can be read as skipping `check_labels()` when there is no GitHub check, or when it fails. That would drop the log-label results from step 5. Lines 69–71 suggest otherwise. State that `check_labels()` always runs after builds finish, and that only the read depends on `github_ok`.
`pr_info/steps/step_4.md:82` — low — `parse(issue["updated_at"])` runs outside the `try`. A malformed timestamp raises ValueError out of `watch()`, and `main` catches only JenkinsError, so the watch ends with a traceback instead of a failed read. That breaks "GitHub errors get their own handling". Parse inside the `try` and turn errors into GitHubReadError.
`pr_info/steps/summary.md:68` — low — The plan leaves `docs/repository-setup/claude-permissions/design-concept.md` unchanged, but the issue lists it as a required doc change. The plan's reason holds: the file only has the `jenkins_watch.sh` allow-list entry. Since this departs from an explicit requirement, it should be confirmed on the issue.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (~line 97), move `logging.disable(logging.ERROR)` out of `main()` into the `if __name__ == "__main__":` block, and state this explicitly so tests that call `main()` don't disable WARNING/ERROR logging for later tests on the same xdist worker.
- In pr_info/steps/step_6.md (~line 83), move the 10-minute GitHub timer check so it runs after `changed` is processed and `previous = current` is set. Before the check, update `last_active` when `current` has running builds. Add a test where a build starts in the same poll the timer would fire on and the watch continues.
- In pr_info/steps/step_6.md (~line 88), state that the `--idle` check stays at the top of the loop, unchanged, and only the GitHub timer moves into the `try`, so `idle` can still fire during a Jenkins outage and the existing idle timing tests keep passing.
- In pr_info/steps/step_6.md (~line 54), increment `empty_reads` only for good reads whose labels `current_status` actually used (the read passed the `updated_at` guard). Add a lagging-read-then-one-passing-read case to the 'in one read only' test and assert that it does not produce `your-turn none`.
- In pr_info/steps/step_6.md (~line 100), add to the test list for tests/tools/test_jenkins_watch.py: update the existing `watch` fakes (`lambda *_: result`, `lambda *_: "jenkins-error"`, `fake_watch(_, options)`) so they accept the new `github=` keyword argument.
- In pr_info/steps/step_6.md (~line 76), state that `check_labels()` always runs after any build finishes, and that only the GitHub read depends on `github_ok`.
- In pr_info/steps/step_4.md (~line 82), move `parse(issue["updated_at"])` inside the `try` and convert parse errors (ValueError/KeyError) into `GitHubReadError`, so a malformed timestamp counts as a failed read instead of crashing `watch()`.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
