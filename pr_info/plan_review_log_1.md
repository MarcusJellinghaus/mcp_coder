# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

`pr_info/steps/step_1.md:59` — low — In the install-text pseudocode, `commit_id[:9] or version_commit or 'unknown'` raises `TypeError` when `commit_id` is `None`. Line 103 tests exactly that case (`vcs_info` without `commit_id`), so the pseudocode should guard for `None` first, e.g. `(commit_id or "")[:9] or …`.
`pr_info/steps/step_4.md:49` — low — `current_about()` now runs inside every `run_hub` test and reads the real package metadata and the checkout's git HEAD (GitPython), because no test patches those lookups. No values are asserted, so the tests stay correct, but every existing `run_hub` test gains real-environment I/O. Consider patching `app.current_about` in the shared `run_engine` fixture, with only the new startup-line test using the real one.

**Decisions**:

tasks

- In pr_info/steps/step_1.md:59, fix the install-text pseudocode so a None commit_id does not raise TypeError: guard before slicing, e.g. `(commit_id or "")[:9] or version_commit or 'unknown'`. The vcs_info-without-commit_id test case at line 103 depends on this.
- In pr_info/steps/step_4.md (around line 49), say that the shared `run_engine` fixture patches `app.current_about` with a stub. Then existing run_hub tests do not read real package metadata or git HEAD. Only the new startup-line test should use the real `current_about`, or a separately controlled one.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

`pr_info/steps/step_4.md:13` — low — The doc change touches only §6 Logging. Step 1 adds a new hub dependency on `mcp_coder.mcp_workspace_git`, but §2 "Where things go" in `docs/hub/architecture.md` (diagram and package table) does not show it. The `tach.toml` hub comment says those dependency entries document §2. Add a one-line §2 mention (hub.core → `mcp_workspace_git` shim, checkout HEAD for Help → About) to the doc change and to the file list at `pr_info/steps/summary.md:54`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 13), extend the planned doc change to cover §2 'Where things go' in docs/hub/architecture.md. Add a one-line mention there of the new hub.core → mcp_workspace_git shim dependency, which reads the checkout HEAD for Help → About. Add docs/hub/architecture.md §2 to the file list at pr_info/steps/summary.md:54.

**Changes**:

push-failed

**Escalate reason**: push-failed
