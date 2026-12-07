# review-implementation review log 1

## Round 1 — 2026-12-07

**Findings**:

src/mcp_coder/hub/core/footer/launch_bot.py:15 — low — `_hhmm` is a third verbatim copy of the helper already in `footer/basic.py` and `footer/rate_limit.py`. Import the existing helper or move it to `footer/base.py` (DRY).
src/mcp_coder/hub/core/cycles/launch_bot.py:120 — low — The early return for "no usable repo" says `"no repo with executor settings"` even when every repo was skipped for some other config error (for example an invalid `repo_url`). The footer summary then gives the wrong reason; a neutral text such as "no usable repo" would fit every case.
src/mcp_coder/hub/core/cycles/launch_bot.py:120 — low — The early return skips `_log_lock_skip` and `_log_error`, so `_skip_line` and `_error_line` keep their old values. If a lock skip is followed by a run with no usable repo, then by a skip with the same holder, the "lock free again" line and the next "lock held by …" line never appear.

**Decisions**:

tasks

- Remove the duplicated `_hhmm` helper from src/mcp_coder/hub/core/footer/launch_bot.py (and the copies in footer/basic.py and footer/rate_limit.py). Move one shared copy into footer/base.py, import it in all three modules, and keep the existing footer tests passing.
- In src/mcp_coder/hub/core/cycles/launch_bot.py:120, change the early-return summary from "no repo with executor settings" to a neutral text such as "no usable repo", so it fits every reason a repo can be skipped. Update any tests that assert the old text.
- In src/mcp_coder/hub/core/cycles/launch_bot.py:120, reset the `_skip_line` and `_error_line` dedup state on the no-usable-repo early return, the same way a normal run resets it. After a lock skip, a no-usable-repo run, and another lock skip with the same holder, the 'lock free again' line and the following 'lock held by …' line must both be logged. Add a test that covers this sequence.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
