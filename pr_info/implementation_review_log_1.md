# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`src/mcp_coder/workflows/vscodeclaude/session_launch.py:209` — low — The comment still says "Both paths are built by mcp-coder", but `open_local_clone` now passes `local_path` from `config.toml` into the Windows `shell=True` command `code "<path>"`, so cmd expands any `%VAR%` in that path. Update the comment, or reject a `local_path` that contains `%`.
`tests/hub/ui/test_repo_extras_ui.py:144` — low — No test covers the acceptance criterion "GitHub link and chores list work while Verify or a clone runs for the same repo". Add one: block `verify_repo` on an event, then check that the link and Chores widgets still respond while the repo's busy slot is held.

**Decisions**:

tasks

- In src/mcp_coder/workflows/vscodeclaude/session_launch.py near line 209, fix the comment that says both paths are built by mcp-coder: `open_local_clone` passes `local_path` from config.toml into the Windows `shell=True` command `code "<path>"`, and cmd expands `%VAR%` in it. Either correct the comment to say this, or reject a `local_path` that contains `%` before launching, and add a unit test for the rejection.
- Add a test in tests/hub/ui/test_repo_extras_ui.py for the acceptance criterion "GitHub link and chores list work while Verify or a clone runs for the same repo". Block `verify_repo` on an event so the repo's busy slot stays held, then check that the GitHub link and the Chores widgets still respond (they stay enabled and trigger their actions). Release the event at the end.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

rebase-needed

**Escalate reason**: rebase
