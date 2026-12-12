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

### Step 1: Split `test_langchain_verification.py` → `test_langchain_provider_checks_helpers.py` — [step_1.md](./steps/step_1.md)

- [ ] Implementation: move the four `_provider_checks` helper test classes unchanged, fix the `test_langchain_contract_rows.py` docstring; collect-only counts add up (51 → 26 + 25), `check_file_size(max_lines=650)` lists none of the step's files
- [ ] Quality checks (the issue's acceptance criteria add pylint, vulture, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

### Step 2: Split `test_langchain_streaming.py` → `test_langchain_streaming_agent.py` — [step_2.md](./steps/step_2.md)

- [ ] Implementation: move the agent-mode helpers and four test classes unchanged, copy the shared helpers, drop `_AGENT_MODE` and unused imports from the original; collect-only counts add up (22 → 10 + 12), `check_file_size(max_lines=650)` lists none of the step's files
- [ ] Quality checks (the issue's acceptance criteria add pylint, vulture, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

### Step 3: Move the approval agent harness → `approval_agent_harness.py` — [step_3.md](./steps/step_3.md)

- [ ] Implementation: move constants through `_allow` unchanged into the non-test harness module, split the module docstring, update imports; collect-only count unchanged (6), `check_file_size(max_lines=650)` lists none of the step's files
- [ ] Quality checks (the issue's acceptance criteria add pylint, vulture, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

### Step 4: Split `test_langchain_agent_streaming.py` → `test_langchain_agent_streaming_usage.py` — [step_4.md](./steps/step_4.md)

- [ ] Implementation: move `_make_ai_message_with_usage` and `TestRunAgentStreamUsage` unchanged, fix the `test_langchain_agent_stream_history.py` docstring; collect-only counts add up (15 → 12 + 3), `check_file_size(max_lines=650)` lists none of the step's files
- [ ] Quality checks (the issue's acceptance criteria add pylint, vulture, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

### Step 5: Split `claude/test_claude_cli_stream_mcp_guard.py` → `claude/test_claude_code_cli_mcp_guard.py` — [step_5.md](./steps/step_5.md)

- [ ] Implementation: move `TestMcpServerGuardInAskClaude` and `TestInitMessageCapture` unchanged, copy `_make_mock_stream`, split the module docstring, update the `test_claude_mcp_guard.py` docstring; collect-only counts add up (17 → 11 + 6), `check_file_size(max_lines=650)` lists none of the step's files
- [ ] Quality checks (the issue's acceptance criteria add pylint, vulture, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: all five splits are pure moves, no `src/` changes, every touched file < 650 lines
- [ ] PR summary prepared
