# Step 3: Split `tests/workflow_utils/test_commit_operations.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`).
Move whole test methods (with their `@patch` decorators) by hand; change nothing inside them.
The only allowed extra edits are imports, the new module docstring, the deletion of the
duplicate `TestParseLLMCommitResponse`, and a new `class TestGenerateCommitMessageWithLLM:`
line with a copy of its docstring in the new file. Produce exactly one commit.

## TDD note

Pure test move plus one duplicate deletion: no new tests and no production code. The "test"
for this step is that the collected count drops by exactly one and all moved tests pass.

## Precondition

Re-read `tests/workflow_utils/test_commit_operations.py` and
`tests/workflow_utils/test_commit_operations_parsing.py`.
- `TestParseLLMCommitResponse.test_parse_llm_commit_response_single_line` in
  `test_commit_operations.py` must be identical (body and docstring) to the method of the same
  name in class `TestParseLLMCommitResponse` of `test_commit_operations_parsing.py`, and must be
  the only test in its class.
- `TestGenerateCommitMessageWithLLM` must contain, in this order, the tests
  `test_generate_commit_message_prompt_file_not_found` through
  `test_generate_commit_message_long_summary_warning` as one contiguous block of 10 tests.
- `tests/workflow_utils/test_commit_operations_llm_errors.py` must not exist yet.

If any of this does not hold, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Modify: `tests/workflow_utils/test_commit_operations.py`
- Create: `tests/workflow_utils/test_commit_operations_llm_errors.py`

## WHAT

| Destination | Receives (unchanged) |
|-------------|----------------------|
| `test_commit_operations_llm_errors.py` (~390 lines) | new `class TestGenerateCommitMessageWithLLM:` with copied docstring `"""Tests for generate_commit_message_with_llm function."""`, then the 10 moved tests: `prompt_file_not_found`, `prompt_exception`, `empty_llm_response`, `claude_api_error`, `llm_exception`, `empty_parsed_message`, `empty_first_line`, `parsing_exception`, `large_diff_warning`, `long_summary_warning` |
| `test_commit_operations.py` (stays, ~255 lines) | the other 8 tests of `TestGenerateCommitMessageWithLLM`: `success`, `with_custom_provider`, `forwards_session_params`, `stage_failure`, `stage_exception`, `no_changes`, `git_diff_none`, `git_diff_exception` |
| deleted | `TestParseLLMCommitResponse` and the `parse_llm_commit_response` import |

New module docstring: `"""Tests for prompt, LLM and parse failures and size warnings of generate_commit_message_with_llm."""`
The file keeps the name `test_commit_operations_llm_errors.py` although it also holds the two
size-warning tests.

## HOW

- New file: copy the original import block verbatim, add the new class line and docstring,
  then paste the 10 tests starting at the first `@patch` decorator of
  `test_generate_commit_message_prompt_file_not_found` (decorators move with their test).
- Original: delete that block and the whole `TestParseLLMCommitResponse` class; remove
  `parse_llm_commit_response` from the import.
- Prune unused imports with `mcp__mcp-tools-py__run_ruff_fix(select=["F401"])`, then run
  `mcp__mcp-tools-py__run_format_code`. Expected leftovers: `test_commit_operations.py` keeps
  `Path`, `Mock`, `patch`, `generate_commit_message_with_llm` (drops `logging`, `pytest`,
  `ClaudeAPIError`); the new file keeps `logging`, `Path`, `Mock`, `patch`, `pytest`,
  `ClaudeAPIError`, `generate_commit_message_with_llm`.

## ALGORITHM

```
baseline = collect-only count of tests/workflow_utils/test_commit_operations.py   # before any edit
verify the duplicate (precondition)
create new file = import block + class line + docstring + 10 moved tests
delete moved block and TestParseLLMCommitResponse from original
ruff fix F401 + format
assert collect-only(original) + (new file) == baseline - 1
```

## DATA

Expected counts (verify against the baseline, which is authoritative):
`test_commit_operations.py` 8, `test_commit_operations_llm_errors.py` 10 — total 18 (baseline 19).

## Done when

- Collect-only counts match `baseline - 1` (`--collect-only -q -n 0`).
- `mcp__mcp-workspace__check_file_size(max_lines=650)` reports neither file.
- The project's checks pass.
- Compact diff shows only moves, imports, the new docstring, the new class line and the
  duplicate deletion.
- One commit, e.g. `test(commit_operations): move LLM error tests to own file, drop duplicate`.
