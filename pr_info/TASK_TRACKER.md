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

### Step 1: Move smoke test and FILE ACCESS section out of verify.py — [step_1.md](./steps/step_1.md)

- [ ] Implementation: new modules `verify_mcp_edit_smoke.py` and `verify_file_access_section.py`, conftest fixture `_mock_smoke_test_prompt_llm`, 18 patch retargets, vulture whitelist entry
- [ ] Quality checks (mypy, ruff, lint-imports, tach, vulture, pylint, pytest unit, collection count 472, file size ≤ 650) — fix all issues
- [ ] Commit message prepared

### Step 2: Move verify_sections helper tests to test_verify_sections.py — [step_2.md](./steps/step_2.md)

- [ ] Implementation: move `TestPromptSource`, `TestEnvironmentSection`, `TestProjectSection`; fix imports and module docstrings
- [ ] Quality checks (mypy, ruff, pytest unit 21 + 15, collection count 472, file size ≤ 650) — fix all issues
- [ ] Commit message prepared

### Step 3: Move MCP config warning tests to test_verify_mcp_config_warnings.py — [step_3.md](./steps/step_3.md)

- [ ] Implementation: move `TestMcpConfigWarnings`, `TestMcpConfigWarningsDynamicWidth`; fix imports and module docstrings
- [ ] Quality checks (mypy, ruff, pytest unit 7 + 19, collection count 472, file size ≤ 650) — fix all issues
- [ ] Commit message prepared

### Step 4: Move main() exit-code tests to test_verify_exit_code_orchestration.py — [step_4.md](./steps/step_4.md)

- [ ] Implementation: move constants, `_MOCK_LLM_RESPONSE`, `TestExitCodeMatrix`, `TestContractViolationExitCode`; fix imports and module docstrings
- [ ] Quality checks (mypy, ruff, pytest unit 18 + 11, collection count 472, file size ≤ 650) — fix all issues
- [ ] Commit message prepared

### Step 5: Move Jenkins orchestration tests to test_verify_jenkins_orchestration.py — [step_5.md](./steps/step_5.md)

- [ ] Implementation: move `TestJenkinsOrchestration`, helpers, `TestJenkinsExitCodeWiring`; fix imports, module docstrings and vulture whitelist comment
- [ ] Quality checks (mypy, ruff, vulture, pytest unit 22 + 5, collection count 472, file size ≤ 650) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the summary (pure moves, allowed edits only)
- [ ] PR summary prepared
