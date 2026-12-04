# review-plan review log 1

## Round 1 — 2026-12-04

**Findings**:

`pr_info/steps/step_4.md:11` — low — The `LABEL_CHANGE` tests go into a new `tests/workflow_utils/test_label_change_pattern.py`, but `tests/workflow_utils/test_label_transitions.py` already covers the module that defines the pattern. The planning principles ask for tests at the module's matching path; put them in the existing file, or say why they need a separate one.
`pr_info/steps/step_4.md:32` — low — Swapping `{LABEL_CHANGE.pattern}` into the `decision` regex makes the match stricter. It now needs text after `label: ` (with `$`), and a non-space token after `to `. The step's tests only check the `change`/`status` groups. Add a `scan_log` test showing that both emitter lines are still classified as `decision`.
`pr_info/steps/step_8.md:17` — low — Step 8 deletes `tools/jenkins_watch_labels.py`, but the module docstring of `tools/jenkins_watch.py` (line 11, "see tools/jenkins_watch_labels.py") is only fixed by step 9's final search. Update that reference in step 8's edit of `tools/jenkins_watch.py`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 11), put the LABEL_CHANGE tests in the existing tests/workflow_utils/test_label_transitions.py, which matches the module that defines the pattern. Drop the new tests/workflow_utils/test_label_change_pattern.py file.
- In pr_info/steps/step_4.md (around line 32), add a scan_log test. Feed it both emitter lines exactly as they are written today, and assert that each one is still classified as `decision` after `{LABEL_CHANGE.pattern}` goes into the `decision` regex. This covers the stricter matching: the regex now needs text after `label: ` and a non-space token after `to `.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-04

**Findings**:

`pr_info/steps/step_8.md:29` — medium — Step 8 moves `configured_executor_job` into `src/mcp_coder/jenkins_tools/watch_since.py`. Until step 9, its only caller is `tools/jenkins_watch.py`, and vulture doesn't scan `tools/`. The only test reference is the string in `monkeypatch.setattr(jenkins_watch, "configured_executor_job", ...)` (`tests/tools/test_jenkins_watch.py:603`), which vulture doesn't count as a use. So step 8's vulture check reports an unused function and the step isn't green. Fix: either add a temporary `vulture_whitelist.py` entry in step 8 and remove it in step 9, or check the other watcher-only helpers too and say how step 8 stays green.
`pr_info/steps/step_9.md:90` — low — "the 19 `make_client` patches" is wrong for `test_watch_cli.py`. `tests/tools/test_jenkins_watch.py` has 17; the other 2 are in `test_jenkins_watch_list.py`, and those stay in `test_watch_list.py`. Fix the count, because the refactoring rules' "nothing silently lost" check relies on it.
`pr_info/steps/step_2.md:59` — low — `make_client` catches every `ValueError` from `create_jenkins_client()`, and that also covers errors raised while `JenkinsClient(url, user, token)` is built (a malformed server URL). Today those are tracebacks; with this change they print a message and exit 1 (watcher: 3). The issue's list of intended behaviour changes doesn't include this. Catch only `ValueError`s raised for missing settings, or name the change as intended.

**Decisions**:

tasks

- In pr_info/steps/step_8.md (around line 29), keep step 8 green under vulture. Add a temporary vulture_whitelist.py entry for configured_executor_job, and for any other watcher-only helper moved in step 8 whose only caller is still under tools/. Then add a matching instruction to pr_info/steps/step_9.md to remove those entries once the callers move into src.
- In pr_info/steps/step_9.md (around line 90), replace 'the 19 make_client patches' with the correct split: 17 patches from tests/tools/test_jenkins_watch.py go to test_watch_cli.py, and 2 from test_jenkins_watch_list.py stay in test_watch_list.py.
- In pr_info/steps/step_2.md (around line 59), state as an intended behaviour change that make_client's ValueError catch also covers errors raised while JenkinsClient(url, user, token) is built, such as a malformed server URL. Those used to be tracebacks; they now print a message and exit 1 (watcher: 3). Add a test for the malformed-URL case.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-04

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
