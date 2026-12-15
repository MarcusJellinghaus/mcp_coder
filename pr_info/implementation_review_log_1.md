# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

`src/mcp_coder/cli/commands/verify/command.py:35` — high — The branch is 8 commits behind `origin/main`, which includes #1911 (command registry, closes #1766). On main, `cli/registry.py` uses the string targets `mcp_coder.cli.commands.verify:execute_verify` and `…verify:configure_verify`. After a rebase, both resolve to the docstring-only `verify/__init__.py`, so `mcp-coder verify` fails with AttributeError, and neither mypy nor a merge conflict will catch it. #1911 landed first, so per the issue this branch must update the registry: move `configure_verify` (added to `verify.py` on main) into `verify/command.py`, point both registry targets at `verify.command`, and update the matching vulture-whitelist entries for the registry's string targets.
`src/mcp_coder/cli/main.py:50` — high — On main, #1911 removed the `execute_verify` import from `cli/main.py` and emptied the re-exports in `cli/commands/__init__.py`. The branch edits both lines, so a rebase conflicts there. After the rebase, the tests that patch `mcp_coder.cli.main.execute_verify` (`tests/cli/commands/verify/test_command.py:27,44`, `test_command_exit_code_cli.py:64`, `test_command_integration.py:157`) patch a name that no longer exists and fail. Re-target them through the registry dispatch, or call `execute_verify(args, probes=…)` directly.
`src/mcp_coder/cli/commands/verify/environment.py:35` — low — The comment says the test-prompt failure branch is "in verify/command.py", but that branch is now `_failure_category` in `verify/llm_test.py`.
`tests/cli/commands/conftest.py:12` — low — `_render` is used only by tests under `tests/cli/commands/verify/` (imported via `from ..conftest import _render`). It belongs in `tests/cli/commands/verify/conftest.py` with the other verify test helpers, which is what mirroring the package asks for.

**Decisions**:

escalate

**Changes**:

escalate

**Escalate reason**: Both high findings only appear once the branch is rebased onto origin/main, which already has #1911 (the command registry). That rebase rewrites history, so it is not a file-change task. A human needs to rebase onto main, then repoint the cli/registry.py targets (execute_verify, configure_verify) to verify.command, move configure_verify into verify/command.py, update the vulture whitelist entries, and retarget the tests that patch mcp_coder.cli.main.execute_verify. While there, fix the stale comment at verify/environment.py:35 and move _render into tests/cli/commands/verify/conftest.py.
