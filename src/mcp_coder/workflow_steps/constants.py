"""Shared constants for workflow_steps.

Generic commit/CI tuning constants live here (the workflow-agnostic middle
tier), so steps can import them downward without reaching up into a specific
workflow package. `implement/constants.py` re-exports the ones its own
staying-in-`implement` code still uses.
"""

from __future__ import annotations

# Directory paths
PR_INFO_DIR = "pr_info"
COMMIT_MESSAGE_FILE = f"{PR_INFO_DIR}/.commit_message.txt"
# Marker an agent writes to declare itself blocked; read + deleted by the workflow.
BLOCKED_FILE = f"{PR_INFO_DIR}/.blocked.txt"

# LLM timeout settings (in seconds)
#
# Every value below is an *inactivity/silence* budget (max seconds with no stdout
# line from `claude`), NOT a wall-clock cap. Since the blocking entrypoint now drains
# the streaming core (stream_subprocess with an inactivity watchdog), each caller's
# `timeout` bounds silence, not total runtime. All are kept below the external CI
# step/build cap so mcp-coder kills a hung call before the external watchdog SIGKILLs it.

# Inactivity/silence budget (max seconds with no stdout line from `claude`), NOT wall-clock.
# 600s gives headroom for a long *silent* MCP tool call (e.g. a multi-minute run_pytest) at the
# tool-using autonomous sites (implement, mypy-fix, CI-fix). Kept below the external CI step/build
# cap so mcp-coder kills a hung call before the external watchdog SIGKILLs it.
LLM_INACTIVITY_TIMEOUT_SECONDS = 600

# CI check constants
# Inactivity budget (was wall-clock), kept below the CI step cap. CI-analysis is a
# pure-LLM call (no MCP tools), so 300s is safe: an LLM emits a token quickly.
LLM_CI_ANALYSIS_TIMEOUT_SECONDS = 300  # 5 minutes of silence for CI failure analysis
CI_POLL_INTERVAL_SECONDS = 15  # Poll CI status every 15 seconds
CI_MAX_POLL_ATTEMPTS = 50  # Max 50 attempts = 12.5 minutes max wait
# Separate, much smaller budget for "no run yet" or "the newest run is still
# the *previous* commit's" (see _poll_for_ci_completion's expected_sha); both
# share one counter. That gap is GitHub's
# run-registration latency - seconds, not minutes - so when no run appears for
# the pushed commit at all (no workflow triggered for it, or another actor
# pushed past it) the poll gives up here instead of burning the full
# CI_MAX_POLL_ATTEMPTS on a wait that cannot succeed.
# The sleep follows each non-final attempt, so 8 attempts wait 7 intervals.
CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS = 8  # Max 8 attempts = ~105 seconds max wait
# A burst of swallowed GitHub lookup failures (5xx, network, repo-lookup
# failure - see mcp-workspace#318's `lookup_failed` flag) is a different
# failure mode from CI legitimately taking a while, so it gets its own
# small budget rather than sharing CI_MAX_POLL_ATTEMPTS. Normal 15s
# cadence - no extra API load versus today's poll.
CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS = (
    3  # Max 3 consecutive attempts = ~30s max added wait
)
# Auto-merge's wait for the CodeQL run on refs/pull/N/head. The first poll has no
# sleep before it, so 21 attempts wait 20 intervals.
CODE_SCANNING_MAX_POLL_ATTEMPTS = 21  # 20 intervals of 15 s = ~5 minutes max wait
CI_MAX_FIX_ATTEMPTS = 4  # Max 4 fix attempts before giving up
CI_NEW_RUN_POLL_INTERVAL_SECONDS = 5  # Poll for new CI run every 5 seconds
CI_NEW_RUN_MAX_POLL_ATTEMPTS = 6  # Max 6 attempts = 30 seconds to detect new run
# Note: CI fix is a tool-using site and uses LLM_INACTIVITY_TIMEOUT_SECONDS (600s).

# Push attempts for workflow pushes. mcp-workspace retries a transient GitHub
# refusal (`[remote rejected] ... (failed)`, HTTP 5xx) and waits 5, 15 and 30 s
# between the attempts. A Jenkins workspace is wiped, so an unpushed commit is lost.
WORKFLOW_PUSH_ATTEMPTS = 4
