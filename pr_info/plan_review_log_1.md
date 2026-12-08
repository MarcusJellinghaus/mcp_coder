# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

`pr_info/steps/step_2.md:30` — medium — The "Behaviour notes" list leaves out changes the issue says the docs must list: three consecutive PR-lookup errors end the PR wait early, and a transient error with no PR exits 1 before `--pr-timeout` runs out. It also never says that the per-poll `WARNING` lines ("CI poll error…" / "PR poll error…") still show under `--llm-truncate`.
`pr_info/steps/step_1.md:124` — low — The `_poll_ci` test uses a poller that returns at once (`AsyncMock`), so the ticker task never runs. The "ticker cancelled / no Still waiting line" check passes whether or not `finally: ticker.cancel()` exists. The poller should yield to the event loop at least once (e.g. `side_effect` with `await asyncio.sleep(0)` before returning) so the test actually checks cancellation.

**Decisions**:

tasks

- In pr_info/steps/step_2.md around line 30, extend the 'Behaviour notes' list to name every behaviour change the issue requires the docs to list: (a) three consecutive PR-lookup errors end the PR wait early; (b) a transient error with no PR found exits 1 before --pr-timeout runs out; (c) the per-poll WARNING lines ('CI poll error…' / 'PR poll error…') still show under --llm-truncate.
- In pr_info/steps/step_1.md around line 124, change the planned _poll_ci ticker-cancellation test so the mocked poller yields to the event loop at least once before returning (e.g. an async side_effect that runs `await asyncio.sleep(0)` and then returns the result). This lets the ticker task start, so the 'ticker cancelled / no Still waiting line' check fails if `finally: ticker.cancel()` is removed.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`pr_info/steps/step_1.md:124` — medium — The `_poll_ci` cancellation test doesn't say how large `ci_timeout=N` must be. With `N <= _HEARTBEAT_INTERVAL` (60), `range(60, N, 60)` is empty, so the ticker finishes as soon as it runs. The "every other task is done" check would then pass even without `finally: ticker.cancel()`, and the test would prove nothing. Fix: require `N > _HEARTBEAT_INTERVAL` (e.g. `ci_timeout=180`) so the ticker is parked in `asyncio.sleep(60)` when the poll returns.

**Decisions**:

tasks

- In pr_info/steps/step_1.md around line 124, state that the _poll_ci cancellation test must use a ci_timeout larger than _HEARTBEAT_INTERVAL (e.g. ci_timeout=180). The ticker is then still waiting in asyncio.sleep(60) when the poll returns, so the 'every other task is done / no Still waiting line' check fails if `finally: ticker.cancel()` is removed. Add a short note explaining why the value must be larger.

**Changes**:

applied
applied

## Round 3 — 2026-12-08

**Findings**:

Review done: the plan covers the issue's requirements and is consistent with the upstream `poll_branch_status` source and the current CLI and tests. I found no critical or high findings.

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
