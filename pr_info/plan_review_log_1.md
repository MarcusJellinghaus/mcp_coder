# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

Reviewed the #1234 plan against the issue and the knowledge-base rules. Three findings; no plan files changed.

pr_info/steps/step_3.md:47 — medium — The config file is read before the untrusted / no-Claude skip (line 48 applies the skip only after the read on line 47). So a syntax error in `config.toml` would stop untrusted sessions and setup-only sessions (no commands, no intervention) before `mcp-coder setup` runs. The issue says the check runs only when Claude starts and the session is not untrusted. Check `spec.untrusted_body` / `_starts_claude(spec)` first, and add a `run_session` test: untrusted spec plus a config reader that raises → no error and no pause.
pr_info/steps/step_3.md:90 — medium — All `_extra_mcp_config` and `run_session` tests (about 15) go into `test_session_setup_flow.py`, which is already about 570 lines and also gets the step 2 tests. That likely pushes it past the project's 750-line file-size limit. Put the new class `TestExtraMcpConfig` in its own test file, e.g. `tests/workflows/vscodeclaude/test_session_setup_extra_mcp.py`, and add it to the summary's file table.
pr_info/steps/step_2.md:50 — low — The step says "all three `build_claude_argv` calls" but `orchestrate` has four, and the list that follows names four; `pr_info/steps/summary.md:51` says "three" too. Change both to "all four" so none of the four calls is left out.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 47-48), reorder the logic so the untrusted / no-Claude skip (`spec.untrusted_body` / `_starts_claude(spec)`) is checked before the config file is read, so a broken config.toml cannot stop untrusted or setup-only sessions. Add a `run_session` test to the step: an untrusted spec plus a config reader that raises → no error and no pause.
- In pr_info/steps/step_3.md (around line 90), put the new `TestExtraMcpConfig` tests (`_extra_mcp_config` and `run_session`) in a new file, `tests/workflows/vscodeclaude/test_session_setup_extra_mcp.py`, not in `test_session_setup_flow.py`. Add the new file to the file table in pr_info/steps/summary.md.
- In pr_info/steps/step_2.md:50 and pr_info/steps/summary.md:51, change "all three `build_claude_argv` calls" to "all four" so it matches the four calls in `orchestrate` that the list names.

**Changes**:

applied
applied
applied
applied
