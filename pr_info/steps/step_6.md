# Step 6 — `step_name` in the review workflows (reviewer, supervisor, retries)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> TDD: write the tests first, then the code. Keep it minimal. Run format, mypy, ruff,
> the targeted unit tests for `tests/workflows/review/`, and `check_file_size`
> (`review/core.py` is at 718/750). One commit.

## WHERE

- `src/mcp_coder/workflows/review/reviewer.py` — `_run_reviewer` (new `retry` keyword) and
  `_get_verdict` (repair index).
- `src/mcp_coder/workflows/review/core.py` — the empty-report loop (~line 211) only.
- Tests: the existing `tests/workflows/review/test_reviewer.py` (mirrors `reviewer.py`).

## WHAT

```python
def _run_reviewer(config, project_dir, provider, mcp_config, settings_file, issue_number,
                  base_branch, round_number: int, max_rounds: int, session_id: str | None,
                  tasks: list[str] | None, ci_note: str | None = None,
                  pr_note: str | None = None, retry: int = 0) -> LLMResponseDict: ...
```

Document `retry`: "0-based index of this fresh review in the empty-report retry loop; ignored when
`tasks` is set".

## HOW

- `_run_reviewer`: compute `step_name` and pass it to `prompt_llm`.
- `_get_verdict`: pass `step_name` built from `round_number` and the existing `attempts` counter.
- `core.py`: `for _ in range(EMPTY_REPORT_RETRIES):` → `for retry in range(EMPTY_REPORT_RETRIES):`
  and add `retry=retry,` to the fresh `_run_reviewer(...)` call (+1 line). The fix-applying call
  (~line 477) is unchanged (it has `tasks`).

## ALGORITHM

```
_run_reviewer:
    if tasks is not None: step_name = f"review_round_{round_number}_apply"
    elif retry:           step_name = f"review_round_{round_number}_retry_{retry}"
    else:                 step_name = f"review_round_{round_number}"
_get_verdict (inside the loop):
    step_name = f"supervisor_round_{round_number}" + (f"_repair_{attempts}" if attempts else "")
```

## DATA

Names: `review_round_2`, `review_round_2_retry_1`, `review_round_2_retry_2`,
`review_round_2_apply`, `supervisor_round_2`, `supervisor_round_2_repair_1`.

## Tests (write first) — in `tests/workflows/review/test_reviewer.py`

Patch `mcp_coder.workflows.review.reviewer.prompt_llm` (and `get_prompt`,
`prepare_llm_environment`, `get_branch_name_for_logging`), reusing that file's existing patterns.

- fresh review round 2, `retry=0` → `"review_round_2"`; `retry=1` → `"review_round_2_retry_1"`.
- `tasks=["x"]`, `session_id="s"` → `"review_round_2_apply"`.
- `_get_verdict` with a parseable first answer → one call, `"supervisor_round_2"`; with an
  unparseable first and parseable second answer → second call `"supervisor_round_2_repair_1"`.
- `core` empty-report loop: patch `reviewer._run_reviewer` to return an empty report twice, then a
  report; assert the `retry` kwargs were `0, 1, 2` (reuse the setup of an existing
  `tests/workflows/review/test_core*.py` round test; if that setup is too heavy, assert the
  kwargs in that existing test file instead).

Existing `tests/workflows/review/test_reviewer.py` must still pass (default `retry=0`).
