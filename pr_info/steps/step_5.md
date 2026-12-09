# Step 5 — Split `test_verify_jenkins.py`: orchestration tests → `test_verify_jenkins_orchestration.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` exactly. Pure test move: move whole top-level statements and change nothing inside them. Edit only imports, the two module docstrings and the one `vulture_whitelist.py` comment. Finish with all checks green and produce exactly one commit.

## Preconditions

- The collection-count call from the summary reports **472**. If not, write one line with the actual count to `pr_info/.blocked.txt` and stop.
- `tests/cli/commands/test_verify_jenkins_orchestration.py` does not exist. If it does, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tests/cli/commands/test_verify_jenkins.py` (699 → ~550)
- `tests/cli/commands/test_verify_jenkins_orchestration.py` (new, ~165)
- `vulture_whitelist.py` (one comment line)

## WHAT

Move `TestJenkinsOrchestration` (1 test, with its class-local autouse fixture `_live_jenkins_verify`), `_run_verify_with_jenkins`, `_server_section`, `_jobs_section` and `TestJenkinsExitCodeWiring` (4) = **5 tests**. Keep the order: helpers above `TestJenkinsExitCodeWiring`.

`test_verify_jenkins.py` keeps the constants, `_full_creds`, `_repos`, `_patch_probes`, `_result`, `_patch_env`, `TestCredentialResolution`, `TestServerSection`, `TestJobsSection` and `TestJenkinsRendering` = **22 tests**.

## HOW

1. `mcp__mcp-tools-py__move_symbol(source_file="tests/cli/commands/test_verify_jenkins.py", symbol_names=["TestJenkinsOrchestration", "_run_verify_with_jenkins", "_server_section", "_jobs_section", "TestJenkinsExitCodeWiring"], dest_file="tests/cli/commands/test_verify_jenkins_orchestration.py", dry_run=True)`. Review, then run. If the output needs more than import fix-ups, move the whole statements by hand instead.
2. The new file imports `_BASE_URL` and `_DOCS` by name:
   ```python
   from tests.cli.commands.test_verify_jenkins import _BASE_URL, _DOCS
   ```
   Import only these constants, never a `Test*` class. Other imports: `Generator`, `Any`, `patch`, `pytest`, `execute_verify`, and from `.conftest`: `_LC_VERIFY`, `_VERIFY`, `_claude_ok`, `_make_args`, `_mcp_servers_ok`, `_minimal_llm_response`, `_mlflow_not_installed`. Drop the ones `test_verify_jenkins.py` no longer uses (e.g. `execute_verify`). Let ruff (F401/F821) confirm.
3. Module docstrings:
   - `test_verify_jenkins_orchestration.py`: `"""Tests for the JENKINS sections inside execute_verify: placement and exit code."""`
   - `test_verify_jenkins.py`: change only the first line to `Tests for verify_jenkins(): credentials, JENKINS / JENKINS JOBS rows and rendering.` Keep the rest of the docstring; it still holds.
4. `vulture_whitelist.py`: in the comment above `_._live_jenkins_verify`, change `# test_verify_jenkins.py - Per-class autouse fixture ...` to `# test_verify_jenkins_orchestration.py - Per-class autouse fixture ...`. Re-wrap the comment lines if needed; the entry stays.

## ALGORITHM (verification)

```
run format_code; mypy; ruff; vulture
pytest <UNIT> on both files -> 22 + 5 pass
collection count == 472
check_file_size(max_lines=650): neither test file listed
full <UNIT> suite once
```

If a check fails and no edit allowed by this step fixes it, write one line to `pr_info/.blocked.txt` and stop.

## DATA

`_server_section(ok: bool) -> dict[str, Any]` and `_jobs_section(ok: bool) -> dict[str, Any]` build section dicts; `_run_verify_with_jenkins(server_result, jobs_result) -> int` returns the exit code. All unchanged. Test count per file: 22 (`test_verify_jenkins.py`), 5 (`test_verify_jenkins_orchestration.py`).

## Commit

`run_format_code`, then commit the three files:
`refactor(tests): move Jenkins orchestration tests out of test_verify_jenkins.py`
