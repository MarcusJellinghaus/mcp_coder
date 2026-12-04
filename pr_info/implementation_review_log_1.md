# review-implementation review log 1

## Round 1 — 2026-12-04

**Findings**:

`tests/jenkins_tools/test_watch.py:348` — low — `test_issue_pattern` duplicates the new `test_issue_pattern_text_is_unchanged` in `tests/jenkins_tools/test_watch_issues.py:284`, which tests the same `watch_issues.issue_pattern(43, repo)` patterns. Drop one, keeping the `a.b` escape case.
`tests/jenkins_tools/test_watch.py:334` — low — The tests of `watch_issues.changed_builds`, `issue_pattern` and `watch_output.list_line` (lines 334–359) stay in `test_watch.py` although they call other modules. Tests should mirror the source layout, so these belong in `test_watch_issues.py` / `test_watch_output.py`.

**Decisions**:

tasks

- Remove the duplicate `test_issue_pattern` from tests/jenkins_tools/test_watch.py:348. Before removing it, make sure `test_issue_pattern_text_is_unchanged` in tests/jenkins_tools/test_watch_issues.py:284 covers the `a.b` regex-escape case. If it does not, add that assertion there.
- Move the tests in tests/jenkins_tools/test_watch.py (lines 334–359) that call other modules into the test files that match the source layout. Tests of `watch_issues.changed_builds` (and any `issue_pattern` tests left after the previous task) go to tests/jenkins_tools/test_watch_issues.py. Tests of `watch_output.list_line` go to tests/jenkins_tools/test_watch_output.py. Then remove any imports in test_watch.py that are no longer used.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-04

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
