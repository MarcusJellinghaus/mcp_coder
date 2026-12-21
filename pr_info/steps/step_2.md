# Step 2 — The implement prompt reads and runs the step's TESTS

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). Implement Step 2 only. In the implementation prompt:
- read the current step's file and run its TESTS;
- limit the #1677 slow-test wording to steps without TESTS;
- add the TESTS paragraph after `[check_instructions]`.

Then update `05-implementation.md`. Write the tests first and use the exact wording below. Step 1 must already be done (`_TESTS_ITEM_PINS` exists in `tests/prompts/test_workflow_prompt_text.py`). If it is missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tests/prompts/test_workflow_prompt_text.py`
- `src/mcp_coder/prompts/prompts.md`: section "Implementation Prompt Template using task tracker"
- `docs/processes-prompts/processes/05-implementation.md`: "Process" list, line 39

## WHAT

### Tests (write first)

In `tests/prompts/test_workflow_prompt_text.py`:

1. Change the last clause of `_IMPLEMENT_FULL_SUITE_SCOPE` to:
   ```python
       "plus, if the step has no TESTS, only those slow or integration tests "
       "that exercise this change directly."
   ```
   The rest of the constant stays the same, including "the fast tests covering the code you changed".
2. Add a constant next to the Step 1 constants:
   ```python
   # Overrides the instructions above it (the [check_instructions] slot and the
   # full-suite bullet), unlike _NO_FULL_SUITE not the project's rules.
   _STEP_TESTS_PRECEDENCE = (
       "The step's TESTS settle which slow or integration tests run; "
       "this overrides the instructions above, not the project's rules."
   )
   ```
3. Add a constant for the skip clause, next to `_STEP_TESTS_PRECEDENCE`:
   ```python
   # A TESTS entry the session cannot run is skipped: no block, no .blocked.txt,
   # and the sub-task is still ticked.
   _STEP_TESTS_SKIP = "that is not a block, write no `.blocked.txt`"
   ```
4. Add a constant for the read-step bullet, next to `_STEP_TESTS_SKIP`:
   ```python
   # The implement LLM finds TESTS only by reading the current step's file.
   _STEP_TESTS_READ = (
       "(`pr_info/steps/step_N.md`), if it exists, "
       "and run the tests its TESTS item names"
   )
   ```
5. Append three entries to `_TESTS_ITEM_PINS`:
   ```python
   ("Implementation Prompt Template using task tracker", _STEP_TESTS_PRECEDENCE),
   ("Implementation Prompt Template using task tracker", _STEP_TESTS_SKIP),
   ("Implementation Prompt Template using task tracker", _STEP_TESTS_READ),
   ```

### Prompt text (`prompts.md` › Implementation Prompt Template using task tracker)

1. Replace `- Read linked files in \`pr_info/steps/\` if referenced` with:
   ```
   - Read the step file for the tracker's current `### Step N` (`pr_info/steps/step_N.md`), if it exists, and run the tests its TESTS item names while you work, together with the tests of the code you changed
   ```
2. In the full-suite bullet, replace the ending `plus only those slow or integration tests that exercise this change directly.` with:
   ```
   plus, if the step has no TESTS, only those slow or integration tests that exercise this change directly.
   ```
3. After the `[check_instructions]` line, add a paragraph of its own (one blank line before it and one after, before `**3. COMPLETE THE STEP**`):
   ```
   The step's TESTS settle which slow or integration tests run; this overrides the instructions above, not the project's rules. If you cannot run a TESTS entry (e.g. no permission for it, missing credentials), skip it and continue: that is not a block, write no `.blocked.txt`, and it does not stop you ticking the sub-task.
   ```

### Doc (`05-implementation.md`, line 39)

Replace the bullet with:
```
- The LLM runs the project's quality checks while working, with only the fast tests of the changed code plus the slow or integration tests named in the step file's TESTS item (for a step without TESTS, those that exercise the change directly; a TESTS entry the session cannot run is skipped); the full test suite runs only in each step's "Quality checks" sub-task, as its prompt tells it to
```

## HOW

- No code change. `_build_prompt` in `src/mcp_coder/workflows/implement/task_processing.py` stays the same, and the LLM reads the step file itself.
- Constraints the new text must meet (all checked by existing tests):
  - The skip clause says `.blocked.txt`, not `pr_info/.blocked.txt`. `test_blocked_file_is_the_only_report_channel` takes the first `\n- ` chunk that contains `pr_info/.blocked.txt` and requires "ONLY" in it. The new paragraph falls into the chunk of the "Mark sub-task complete" bullet, so it must not contain that path.
  - The prompt contains no "stop and report".
  - The prompt is language-neutral (in `_SLOTTED_PROMPTS`): no "pytest", "mypy", "pylint" or "python project".
  - `[check_instructions]` stays on a line of its own.

## ALGORITHM

None. This is text only.

## DATA

`_TESTS_ITEM_PINS` gains a third, fourth and fifth `(prompt_name, text)` entry.

## TESTS

- Write or change: `tests/prompts/test_workflow_prompt_text.py`
- Unit tests that must still pass: `tests/prompts/test_workflow_prompt_text.py`, `tests/workflows/implement/test_task_processing_blocked.py`, `tests/prompts/test_prompt_loader.py`
- Slow or integration tests: none
