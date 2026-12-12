# Step 3 — split `tests/icoder/test_app_core.py`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_3.md`) exactly. Pure move of the token and cache usage
tests; only imports change otherwise. Produce one commit.

## Precondition
Run `--collect-only -q -n 0 tests/icoder/test_app_core.py`. If the count is not
49, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- New: `tests/icoder/test_app_core_token_usage.py`
- Modified: `tests/icoder/test_app_core.py`

## WHAT
- New file: one-line module docstring (AppCore token and cache usage
  tracking), the original import block, and these 8 contiguous tests moved
  unchanged:
  `test_token_usage_initial_state`, `test_stream_llm_updates_token_usage`,
  `test_stream_llm_cumulative_tokens`, `test_stream_llm_no_usage_data`,
  `test_stream_llm_updates_cache_usage`, `test_stream_llm_no_cache_in_usage`,
  `test_stream_llm_cumulative_cache`,
  `test_stream_llm_claude_cli_done_event_cache_regression`.
- Fixtures `app_core`, `event_log` come from `tests/icoder/conftest.py`
  unchanged.
- Original keeps 41 tests; `TokenUsage` leaves its import.

## HOW
Hand move; remove unused imports in both files (ruff `F401` fix), then format.

## ALGORITHM
```
create token_usage file: docstring, imports, 8 tests
delete the 8 tests from original
drop unused imports; format; verify
```

## DATA
Test counts: original 41 + token_usage 8 = 49.

## Verification
- `--collect-only -q -n 0` on both files: 41 + 8.
- `check_file_size(max_lines=650)` does not list either file.
- Targeted tests of both files pass; project checks per CLAUDE.md.
