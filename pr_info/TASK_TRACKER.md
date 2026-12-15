# Task Status Tracker

## Instructions for LLM

This tracks **Feature Implementation** consisting of multiple **Tasks**.

**Summary:** See [summary.md](./steps/summary.md) for implementation overview.

**How to update tasks:**

1. Change [ ] to [x] when implementation step is fully complete (code + checks pass)
2. Change [x] to [ ] if task needs to be reopened
3. Add brief notes in the linked detail files if needed
4. Keep it simple - just GitHub-style checkboxes

**Task format:**

- [x] = Task complete (code + all checks pass)
- [ ] = Task not complete
- Each task links to a detail file in steps/ folder

---

## Tasks

### Step 1: Exit-neutral failures render `[WARN]`
See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: "Claude MCP list unreadable" `[ERR]` row
See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: The recording builder decides the exit code
See [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Section printers stop returning ok flags
See [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 5: Move `verify_jenkins` to `jenkins_operations`
See [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 6: Move the setup diagnosis to `install/setup_state.diagnose_setup`
See [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 7: `VerifyProbes`; the script and its helpers call probes
See [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 8: Convert the exit-code tests to fake probes (holds the conversion recipe)
See [step_8.md](./steps/step_8.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 9: Convert `test_verify.py` to fake probes
See [step_9.md](./steps/step_9.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 10: Convert the command, provider-resolution and integration-style tests to fake probes
See [step_10.md](./steps/step_10.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 11: Convert the orchestration tests to fake probes
See [step_11.md](./steps/step_11.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 12: Convert the section-wiring, Jenkins and GitHub security tests to fake probes
See [step_12.md](./steps/step_12.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 13: Convert the MCP orchestration and MCP servers tests to fake probes
See [step_13.md](./steps/step_13.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 14: Convert the MCP config-warnings and MCP edit smoke tests to fake probes
See [step_14.md](./steps/step_14.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 15: Convert `test_verify_alignment.py` to fake probes
See [step_15.md](./steps/step_15.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 16: Convert the required-servers and LLM TEST section tests to fake probes
See [step_16.md](./steps/step_16.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 17: Convert the CONFIG and PROMPTS section tests to fake probes
See [step_17.md](./steps/step_17.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 18: Convert project, file-access and unit tests to injected callables
See [step_18.md](./steps/step_18.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 19: Remove the legacy patch surface; guard test; `execute_verify` test seam
See [step_19.md](./steps/step_19.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 20: Create the `verify/` package; move the tests to the mirror folder
See [step_20.md](./steps/step_20.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 21: Move formatting, environment, config, prompts and project modules into the package
See [step_21.md](./steps/step_21.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 22: Move file access, MCP, LLM, smoke test and install-hint code; delete `verify_sections.py`
See [step_22.md](./steps/step_22.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 23: Extract the remaining sections from `_run_verify`
See [step_23.md](./steps/step_23.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 24: Split `toolkit_rows`
See [step_24.md](./steps/step_24.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 25: Docs
See [step_25.md](./steps/step_25.md)

- [x] Implementation (docs changes)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review — review the full branch diff against the base branch
- [ ] PR summary prepared (include the `_compute_exit_code` audit table from summary.md)

### Audit: `_compute_exit_code` rules → the row that shows them (confirmed by step 3 tests)

| Rule | Row that shows it | Test |
|---|---|---|
| `config_has_error` | CONFIG row from an entry with `status="error"` | `test_config_error` |
| `mcp_config_ok is False` | MCP CONFIG `.mcp.json [ERR]` | `test_malformed_mcp_json`, `test_malformed_mcp_config_exit_1` |
| `not prompts_ok` | PROMPTS `System/Project prompt [ERR] … configured but not found` | `test_configured_prompt_missing` |
| `not project_ok` | any PROJECT `[ERR]` | `test_project_err_row`, `test_project_result_drives_exit_code` |
| `not file_access_ok` | any FILE ACCESS `[ERR]` | `test_file_access_invalid_rules` |
| `not test_prompt_ok` | LLM TEST `Test prompt [ERR] FAILED (…)` | `test_test_prompt_failed` |
| GitHub `overall_ok` False | GITHUB error-severity `[ERR]` | `test_github_failure_returns_exit_1` |
| Git `overall_ok` False | GIT error-severity `[ERR]` | `test_git_failure_returns_exit_1` |
| `jenkins_ok is False` | JENKINS / JENKINS JOBS `[ERR]` | `test_jenkins_server_failure`, `test_jenkins_job_failure` |
| Claude `overall_ok` (Claude active) | BASIC VERIFICATION `[ERR]` | `test_claude_active_claude_broken` |
| LangChain `overall_ok` (LangChain active) | LLM PROVIDER DETAILS `[ERR]` | `test_langchain_active_langchain_broken` |
| LangChain `mcp_result` (LangChain active) | MCP SERVERS (via langchain-mcp-adapters) `[ERR]` | `test_langchain_active_mcp_servers_fail` |
| `claude_mcp_ok is False` (Claude active) | MCP SERVERS (via Claude Code) `[ERR]`; unreadable list → `claude mcp list [ERR]` row | `test_claude_active_claude_mcp_server_fails`, `test_claude_active_claude_mcp_list_unreadable` |
| `tools_exposed_ok is False` | LLM TEST `Tools exposed to model [ERR]` | `test_tools_exposed_failed` |
| MLflow enabled and broken | MLFLOW `[ERR]` on tracking URI / connection / experiment | `test_mlflow_enabled_and_broken` |

Each test asserts the `[ERR]` row appears in that section only. Exit 0 (only `[WARN]`): MLflow not installed /
disabled, for-completeness MCP sections, ENVIRONMENT package missing, `available_models` failing, GitHub host
unreachable. `langchain_core` missing now exits 1 (`test_langchain_core_missing`).
