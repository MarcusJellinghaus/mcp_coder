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
