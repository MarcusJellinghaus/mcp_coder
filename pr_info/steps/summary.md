# Issue #2034: replace `IssueManager.get_issue` with `find_issue`

## Goal

A command reports "issue not found" only when the issue doesn't exist, and reports a GitHub
failure as such.

## `find_issue` contract (mcp-workspace, already installed)

| Outcome | Result |
|---|---|
| Issue exists | `IssueData` |
| 404 / 410 | `None` |
| Anything else (5xx, network, 401/403, rate limit, no repo access, transferred, invalid number) | raises (`GithubException`, `requests` errors, `RuntimeError`, `ValueError`) |

Its `@log_function_call` decorator already logs a real failure with a traceback. Callers add one
line without a traceback.

## Architectural / design changes

- **Two signals instead of one.** `number == 0` meant both "missing" and "failed". Now `None`
  means missing and an exception means failed. Each caller handles both where it reads.
- **One new exception, `IssueReadError`**, in `create_plan/prerequisites.py`, next to
  `BaseBranchMissingError` and used the same way: `check_prerequisites` raises it,
  `steps.require_issue` turns it into a `WorkflowAbort` (reason `prereq`, own stage).
  The `(bool, IssueData)` return type stays; `False` now only means "not found".
- **No shared helper, no new module, no new dependency.** Module boundaries are unchanged.

## Behaviour per caller

| Caller | Missing issue | Read failure | Rate limit |
|---|---|---|---|
| `gh-tool set-status` | ERROR, exit 1 | ERROR, exit 1 | as read failure |
| `gh-tool checkout-issue-branch` | ERROR, exit 1 | ERROR, exit 2 (existing outer handler) | as read failure |
| `create_plan` | stage "issue not found" | stage "GitHub read failed" | as read failure |
| vscodeclaude status | `(None, None)`, "not found" warning | `(None, None)`, "failed" warning | raised |
| vscodeclaude intervention | ERROR, return 1 | ERROR, return 1 | raised |

## Constraints for every step

- Catch `Exception` around the read, not only `GithubException`.
- Where rate limits are passed on, `raise_if_rate_limited(exc)` is the first call in the `except`.
- Failure tests use a plain 502 or a connection error (some connection failures count as rate
  limits).
- In tests, configure `find_issue` explicitly (an unconfigured mock returns a truthy value) and
  move every `get_issue` assertion, `assert_not_called()` included, to `find_issue`.
- Keep the "Updated issue #… to …" line: `jenkins_operations` parses it.
- `create_empty_issue_data` and the `number == 0` check after `set_labels` stay.
- Don't touch `mock_repo.get_issue` in `tests/workflow_utils/test_label_transitions.py` (PyGithub).

## Files

No files or folders are created outside `pr_info/`.

| Step | Source / docs modified | Tests modified |
|---|---|---|
| 1 | `src/mcp_coder/cli/commands/set_status.py` | `tests/cli/commands/test_set_status_execute.py`, `test_set_status_from_status.py` |
| 2 | `src/mcp_coder/cli/commands/gh_tool.py` | `tests/cli/commands/test_gh_tool_checkout.py` |
| 3 | `src/mcp_coder/workflows/create_plan/prerequisites.py`, `steps.py`; `docs/processes-prompts/processes/02-plan-creation.md`, `docs/processes-prompts/claude_cheat_sheet.md` | `tests/workflows/create_plan/test_prerequisites.py`, `test_prerequisites_trust.py`, `test_phase_lines.py`, `test_steps.py`, `test_failure_handling.py` |
| 4 | `src/mcp_coder/workflows/vscodeclaude/status.py` | `tests/workflows/vscodeclaude/test_status_display.py`, `test_status_unknown.py`, `test_cache_aware.py` |
| 5 | `src/mcp_coder/workflows/vscodeclaude/intervention.py`; `docs/hub/data-inventory/issue.md`, `docs/hub/mcp-workspace-improvements.md` | `tests/workflows/vscodeclaude/test_intervention.py`, `tests/cli/commands/coordinator/test_vscodeclaude_trust.py` |

## Out of scope

`set_labels` and other functions that hide GitHub failures.
