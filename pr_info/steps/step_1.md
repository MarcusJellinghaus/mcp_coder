# Step 1 — Rename the CodeQL key in the verify test mocks

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Rename the mocked GITHUB SECURITY row key `codeql_workflow` to `codeql` in the two test
> files listed below. Change nothing else. Run the checks listed in this step and make exactly one commit.

## Precondition

Check that mcp-workspace's merged code uses the key `codeql`: run `search_reference_files(reference_name="mcp-workspace",
glob="src/mcp_workspace/github_operations/security_rows.py", pattern="\"codeql\":")`.
If it finds no match, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tests/cli/commands/conftest.py`: the autouse fixture `_mock_github_security_rows()`
- `tests/cli/commands/test_verify_github_security_section.py`: the module constant `_SECURITY_KEYS`

## WHAT

- `_mock_github_security_rows() -> Generator[MagicMock, None, None]`: the `default` dict key
  `"codeql_workflow"` becomes `"codeql"`. The value stays
  `{"ok": True, "value": "found in codeql.yml", "severity": "warning"}`, and the key stays in
  the same position (between `secret_scanning_push_protection` and `code_scanning_alerts`).
- `_SECURITY_KEYS: tuple[str, ...]`: the entry `"codeql_workflow"` becomes `"codeql"`, in the same position.

## HOW

Plain string edits with `edit_file`. Imports and fixture wiring stay the same.

## ALGORITHM

```
edit conftest.py:     "codeql_workflow": {  ->  "codeql": {
edit test_verify_github_security_section.py:  "codeql_workflow",  ->  "codeql",
search tests/ and src/ for "codeql_workflow" -> expect no matches
```

## DATA

The mocked `github_security_rows` return value keeps 7 keys in display order:
`dependabot_config, dependabot_alerts, dependabot_security_updates, secret_scanning,
secret_scanning_push_protection, codeql, code_scanning_alerts`.

## TDD note

This step only renames a key in test data, so there is no new behaviour and no new test.
The existing tests are the check.

## Checks (all must pass)

1. `run_pytest_check(extra_args=["-n", "auto", "tests/cli/commands/test_verify_github_security_section.py"])`
2. Fast unit suite: `run_pytest_check(extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"])`
3. `run_pylint_check`, `run_mypy_check`
4. `run_format_code`

## Commit

`test(verify): rename mocked CodeQL row key to codeql`
(commit with `paths=["tests/cli/commands/conftest.py", "tests/cli/commands/test_verify_github_security_section.py"]`)
