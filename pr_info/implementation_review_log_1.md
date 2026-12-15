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
