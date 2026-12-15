# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

Review complete: the 295 targeted tests pass, all 29 import-linter contracts are kept, and the requirements of #1872 are covered. One low finding:

src/mcp_coder/hub/core/sources/jenkins.py:432 — low — `read_log` cuts warnings at 200 characters (`log_excerpt`) before `_scrub` runs `scrub_text`. A GitHub token split by that cut has fewer than the 16 characters `_TOKEN_RE` needs after its `ghp_`/`github_pat_` prefix, so the regex misses it and up to 15 of its characters stay unredacted in Details and the tooltip. Fix: run `scrub_text` on each match before the warning cut, e.g. scrub in `_read_log` before `log_excerpt`, or cut after `_scrub`.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/sources/jenkins.py (around line 432), redact secrets before the 200-character warning cut. Either run scrub_text on each matched warning before log_excerpt cuts it, or cut after _scrub. This stops a GitHub token split by the cut from slipping past _TOKEN_RE.
- Add a unit test where a ghp_/github_pat_ token crosses the 200-character cut in a warning line. Assert that none of the token's characters appear in the stored log excerpt.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

tests/jenkins_operations/test_console_log.py:433 — low — The issue's Done-when list asks for a test of an `unstable` build whose only match is a warning. Both tests that come close (`test_read_log_cuts_a_long_warning_of_an_unstable_build` here, and `tests/hub/core/sources/test_jenkins_finished.py:418`) also put a `Finished: UNSTABLE` line in the log. That line is scanned and counted as a `decision` match, so the warning is never the only match. Fix: put the warning inside a command section (the `Finished:` line then falls outside the scan), or drop the `Finished:` line, and assert `matches == (warning,)` and `total == 1`.

**Decisions**:

tasks

- Add or adjust a test in tests/jenkins_operations/test_console_log.py (around line 433, test_read_log_cuts_a_long_warning_of_an_unstable_build) for the issue's Done-when case: an unstable build whose only match is a warning. Either drop the 'Finished: UNSTABLE' line from the log or put the warning inside a command section so the Finished line is outside the scan. Then assert matches == (warning,) and total == 1.

**Changes**:

applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
