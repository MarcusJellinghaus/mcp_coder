# review-implementation review log 1

## Round 1 — 2026-12-07

**Findings**:

- `src/mcp_coder/hub/core/sources/build_refresh.py:134` — medium — A refresh that keeps failing is retried on every follower run. The source follows `jenkins`, so that is every 10 s, for up to 2 h until the build leaves `FINISHED_BUILDS`. Each retry costs GitHub requests (`refresh_issue_in_cache` also re-lists links) and logs a WARNING (720 per build). The spec says to retry on the next run. Back off per build, or log only the first failure per build.
- `src/mcp_coder/hub/core/assess/jenkins_mismatch.py:63` — low — `_running` only looks at `part.newest`. If an issue has a running build and a newer build that has already finished (a manual rebuild or re-dispatch), the running build is missed. That can fire M1 ("no build running, label is stuck") while a build of that step is running, and can suppress M2. Pick the newest build with `status == "running"` instead.
- `src/mcp_coder/hub/core/assess/jenkins_cell.py:51` — low — The fallback to `RowMemory.last_build` can keep a build shown as "running", with its minutes growing, after Jenkins stops reporting it. This happens when credentials are removed (`EXECUTORS` = `Fact(None)` has no error, so the cell is not greyed) or when a repo loses its `executor_job_path`. Ignore a `last_build` with `status == "running"` when it comes from memory.
- `src/mcp_coder/hub/core/columns/jenkins.py:58` — low — The tooltip shows the raw LABEL or display name. The issue asks for the parsed label (repo / issue / step), and only the step is shown in parsed form.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/sources/build_refresh.py (around line 134), add per-build backoff for failed refreshes so a build whose refresh keeps failing is not retried on every follower run. Track failures per build, for example as a consecutive-failure count with an exponentially growing next-retry time, capped at a sensible maximum. Skip the refresh until that time has passed. Log the WARNING only on the first failure per build, and at DEBUG after that. Add tests for both: a failing build is not retried on the next run inside the backoff window, and the warning is logged only once per build.
- In src/mcp_coder/hub/core/assess/jenkins_mismatch.py (around line 63), change `_running` so it no longer checks only `part.newest`. It should pick the newest build with `status == "running"`, so a running build is still found when a newer build has already finished. Add tests: an issue with a running build plus a newer finished build must not fire M1, and must still be evaluated for M2.
- In src/mcp_coder/hub/core/assess/jenkins_cell.py (around line 51), ignore a `RowMemory.last_build` from memory when its `status == "running"`. Without that, a build stays shown as running with growing minutes after Jenkins stops reporting it, for example when credentials are removed or a repo has no `executor_job_path`. Add a test for the case where `EXECUTORS` is `Fact(None)` and memory holds a running build.
- In src/mcp_coder/hub/core/columns/jenkins.py (around line 58), make the tooltip show the parsed label (repo / issue / step) instead of the raw LABEL or display name. Fall back to the raw value only when parsing fails. Add or update the tooltip tests for both the parsed and the fallback case.

**Changes**:

rebase-needed

**Escalate reason**: rebase
