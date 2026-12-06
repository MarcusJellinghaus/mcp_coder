# review-plan review log 1

## Round 1 — 2026-12-06

**Findings**:

pr_info/steps/step_9.md:16 — high — The autouse fixture `_mock_print_project_section` in `tests/cli/commands/conftest.py:252` mocks `_print_project_section` with a side_effect that takes exactly 3 arguments (`_header(_project_dir, _symbols, out)`). Step 9 adds a 4th positional argument (`claude_env`), so every `_run_verify` test that uses this mock will raise TypeError. The step does not list this conftest. Fix: list it in WHERE and give the side_effect a 4th (default) parameter.
pr_info/steps/step_9.md:80 — high — The planned orchestration tests in `test_verify_llm_test_section.py` that expect a PROJECT `[ERR]` row and exit code 1 cannot pass while the autouse mock replaces `_print_project_section` and always returns True. Fix: state how these tests get past the mock (patch in the real function, or a side_effect that calls `claude_settings_rows`), or assert on the `claude_env` passed to the mock and on `project_ok`.
pr_info/summary.md:29 — medium — The issue says the implementer must check the Windows managed-settings path, and whether Claude reads a `managed-settings.d/` drop-in directory, against the Claude Code docs, and scan the directory only if it is read. The plan keeps both as unverified assumptions. It also scans the drop-in directory regardless, which can cause a false hard stop if Claude does not read it.
pr_info/steps/step_1.md:24 — medium — Step 1 hardcodes `MANAGED_SETTINGS_FILES` and always globs `managed-settings.d`. It has no instruction to confirm the paths (including any older Windows path Claude still reads) or to record the result in the module docstring. Add that as part of step 1.
pr_info/steps/step_6.md:58 — low — On Windows, `tmp_path` is usually under `USERPROFILE`, so the scanner shows a project or user file as `~\AppData\...`. Tests that look for `str(tmp_path / ...)` in stdout or in the error message (steps 2, 4, 6, 9) would fail. Tell the tests to match the key plus the path tail, or to build the expected text the same way the scanner does.

**Decisions**:

tasks

- In pr_info/steps/step_9.md, add tests/cli/commands/conftest.py to WHERE. Tell the implementer to give the autouse `_mock_print_project_section` side_effect (conftest.py:252) a 4th parameter, `claude_env=None`, so it accepts the new `claude_env` argument and existing `_run_verify` tests don't raise TypeError.
- In pr_info/steps/step_9.md (around line 80), say how the orchestration tests in test_verify_llm_test_section.py get past the autouse mock. Choose one: the tests that expect a PROJECT [ERR] row and exit code 1 patch the real `_print_project_section` back in, or they assert on the `claude_env` passed to the mock and on `project_ok`. Make the expected output match the option chosen.
- In pr_info/steps/step_1.md, add an instruction to check `MANAGED_SETTINGS_FILES` against the Claude Code docs: the Windows managed-settings path, any older Windows path Claude still reads, and whether Claude reads a `managed-settings.d/` drop-in directory. Record the results in the module docstring. Glob `managed-settings.d` only if the docs confirm Claude reads it; otherwise leave it out. Update pr_info/summary.md:29 to match, with no unverified assumptions left.
- In pr_info/steps/step_2.md, step_4.md, step_6.md and step_9.md, change the tests that look for `str(tmp_path / ...)` in stdout or in error messages. On Windows, `tmp_path` sits under USERPROFILE and the scanner shows it as `~\...`. Have the tests match the key plus the path tail, or build the expected text with the same display-path helper the scanner uses.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-06

**Findings**:

pr_info/steps/step_9.md:107 — medium — The two verify tests for a key that exists only in the `--settings` file (Claude provider at line 107, langchain at line 112) can't work as written. The autouse `_mock_resolve_claude_settings_path` fixture in `tests/cli/commands/conftest.py:164-180` patches `mcp_coder.cli.commands.verify.resolve_claude_settings_path` to return `None`. So the Claude case never scans the file and never gets the expected `[ERR]` row or exit code 1, and the langchain "no row, exit 0" case passes without testing anything. Fix: both tests patch `mcp_coder.cli.commands.verify.resolve_claude_settings_path` to return the `--settings` file path.
pr_info/steps/step_1.md:98 — low — The `_display` rule (path string "starts with home" → `"~" + rest`) has no separator check. With home `C:\Users\bob`, a file under `C:\Users\bobby\...` would show as `~by\...`, so the message names the wrong file. Fix: replace home only when the path equals home or starts with home plus a path separator, for example by comparing path parts or using `Path.is_relative_to`.

**Decisions**:

tasks

- In pr_info/steps/step_9.md (around lines 107 and 112), fix the two verify tests for a key that exists only in the `--settings` file (Claude provider and langchain). Each test must patch `mcp_coder.cli.commands.verify.resolve_claude_settings_path` to return the `--settings` file path, which overrides the autouse `_mock_resolve_claude_settings_path` fixture that returns None. Without the patch, the Claude test never reaches the expected [ERR] row and exit code 1, and the langchain 'no row, exit 0' test passes without testing anything.
- In pr_info/steps/step_1.md (around line 98), change the `_display` rule so it replaces home with `~` only when the path equals home or lies under it as a path (use `Path.is_relative_to(home)` or compare path parts), not on a plain string prefix. Add a test case where `C:\Users\bobby\...` with home `C:\Users\bob` is not shortened.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-06

**Findings**:

pr_info/steps/step_1.md:77 — medium — "If no docs can be reached, stop and report instead of guessing" lets an implementer with no web access (headless Jenkins) block step 1 and every later step. Planning should settle the Windows managed-settings path, the legacy `C:\ProgramData\ClaudeCode\` path and whether `managed-settings.d/` is read, and write the results into the step, so implementation starts with no open question.
pr_info/steps/step_9.md:94 — medium — The control case needs exit code 0 with the real `_print_project_section`. The real section returns False when the project has no config file (`Toolkit` row is `[ERR]`, see `verify_sections.py` docstring), and `setup_rows` / `check_type_hints_row` read the tmp project. "Fix the test project setup" names nothing to create, so this test may take several fix cycles. Either list the files it needs (pyproject with toolkit config) or patch `toolkit_rows` / `setup_rows` / `check_type_hints_row` in `verify_sections` to return True.

**Decisions**:

dismiss

**Changes**:

dismiss
