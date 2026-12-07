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

### Step 1: Scanner and test-isolation fixture — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests in `tests/llm/test_claude_settings.py`, scanner in `llm/claude_settings.py`, autouse fixture in `tests/conftest.py`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 2: Claude provider check — [step_2.md](./steps/step_2.md)

- [x] Implementation: tests in `test_claude_code_cli_streaming.py`, `raise_if_overridden` in `ask_claude_code_cli_stream`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 3: implement failure comment carries the exception text — [step_3.md](./steps/step_3.md)

- [x] Implementation: test in `test_task_processing.py`, exception text as `TaskOutcome` detail in `process_single_task`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 4: `run_session` check (vscodeclaude) — [step_4.md](./steps/step_4.md)

- [x] Implementation: tests in `test_session_setup_flow.py`, `_claude_settings_ok` in `session_setup.py`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 5: iCoder check — [step_5.md](./steps/step_5.md)

- [x] Implementation: tests in `tests/icoder/test_env_setup.py`, `settings_file` param + check in `setup_icoder_environment`, caller in `cli/commands/icoder.py`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 6: `setup --check` exit codes 0 / 10 / 11 — [step_6.md](./steps/step_6.md)

- [ ] Implementation: tests in `test_setup_command.py` and `test_setup_integration.py`, `cli/commands/setup.py` and `--check` help in `cli/parsers.py`
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

### Step 7: `.bat` launchers + cmd.exe tests — [step_7.md](./steps/step_7.md)

- [ ] Implementation: `tests/launchers/test_launchers_cmd.py`, `claude.bat` Step 5b, block in `claude_local.bat`
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

### Step 8: `.sh` launchers + bash tests — [step_8.md](./steps/step_8.md)

- [ ] Implementation: `tests/launchers/test_launchers_bash.py`, `claude.sh` Step 5b, block in `claude_local.sh`
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

### Step 9: `verify` PROJECT rows and LLM TEST gate — [step_9.md](./steps/step_9.md)

- [ ] Implementation: tests in `test_verify_setup.py` and `test_verify_llm_test_section.py`, `claude_settings_rows`, `_print_project_section`, `_run_verify` gate, conftest `_header` param
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

### Step 10: Docs — [step_10.md](./steps/step_10.md)

- [ ] Implementation: `docs/repository-setup/claude-code.md`, `docs/environments/environments.md`, `docs/configuration/setup.md`, `docs/cli-reference.md`
- [ ] Quality checks (pytest incl. `tests/docs`) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
