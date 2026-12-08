# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

src/mcp_coder/cli/commands/check_branch_status.py:128 — low — `_poll_ci` has two copies of the `poll_branch_status(project_dir, ci_timeout=ci_timeout, pr_timeout=0)` call, one for LLM mode and one for human mode. Making only the start line and the ticker depend on `llm_mode` (e.g. `ticker = None` in LLM mode) would leave a single call.
src/mcp_coder/cli/commands/check_branch_status.py:254 — low — `--wait-for-pr` reuses `pr_poll.report` even when `pr_found is True` and `wait_context is None`. That happens when an upstream is set but there is no local `origin/<branch>` ref and a PR exists. The poller then puts "Push branch to remote before waiting for PR or CI" into the recommendations, and with `--ci-timeout 0` that report is printed as is. This output change is not in the issue's list of accepted behaviour changes, and no test covers it.

**Decisions**:

tasks

- In src/mcp_coder/cli/commands/check_branch_status.py near line 254, stop `--wait-for-pr` from reusing `pr_poll.report` as is when `pr_found is True` and `wait_context is None` (upstream set, no local `origin/<branch>` ref, PR exists). With `--ci-timeout 0`, the printed report must not include the 'Push branch to remote before waiting for PR or CI' recommendation, since a PR was found. Make the output match the issue's accepted behaviour changes. Then add a test that covers this case (PR found, no `wait_context`, `--ci-timeout 0`) and checks that the misleading recommendation is gone.

**Changes**:

applied
applied

## Round 2 — 2026-12-08

**Findings**:

`docs/cli-reference.md:537` — low — The docs say `--wait-for-pr` "exits 2 when … there is no local `origin/<branch>` ref". The code (`check_branch_status.py:251-258`) exits 2 only when no PR is found. If a PR exists, it continues and collects the report again. The behaviour note at `docs/cli-reference.md:546` has the same gap. Both should say "and no PR exists".

**Decisions**:

tasks

- In docs/cli-reference.md, fix the `--wait-for-pr` description at line 537 and the behaviour note at line 546. Each one should say that the command exits 2 only when there is no local `origin/<branch>` ref and no PR exists. That matches check_branch_status.py:251-258: when a PR exists, the command continues and collects the report again.

**Changes**:

applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
