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

## Round 2 — 2026-12-21

**Findings**:

pr_info/steps/step_3.md:94 — high — The step tells the new test file to copy the flow file's fake-run pattern. That pattern imports `subprocess` for `CompletedProcess`, but `.importlinter` forbids `subprocess` everywhere except `tests.workflows.vscodeclaude.test_session_setup_flow`. So `test_session_setup_extra_mcp.py` would break the import contract in CI. mypy, ruff and pytest still pass, so the step's own checks won't catch it. Fix: tell the step to have the local fake return `types.SimpleNamespace(returncode=0, stdout="", stderr="")` and not import `subprocess`. The alternative is to add the new test file to both `ignore_imports` lists in `.importlinter` and list that change under WHERE.
pr_info/steps/step_2.md:84 — low — The issue's acceptance list names the repo session (no issue number) as an interactive launch that must get the extra path. The planned `orchestrate` flow tests cover only intervention, single-command and multi-command sessions. Add a repo-session spec (`issue_number=None`) whose bare `claude` argv must contain `extra`.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 94), have the fake run in `tests/workflows/vscodeclaude/test_session_setup_extra_mcp.py` return `types.SimpleNamespace(returncode=0, stdout="", stderr="")` instead of `subprocess.CompletedProcess`. Say explicitly that the file must not import `subprocess`, because `.importlinter` allows that import only in `test_session_setup_flow`.
- In pr_info/steps/step_2.md (around line 84), add an `orchestrate` flow test for a repo session (`issue_number=None`): the bare `claude` argv must contain the extra MCP config path.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
