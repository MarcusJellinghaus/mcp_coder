# Step 6 — Remove `_run_all_checks` and `FixTexts`

See [summary.md](./summary.md), section "Per-request checks and permissions".
After step 5 nothing in `src/` uses `_run_all_checks` or `FixTexts`; only
their tests do.

## WHERE

- `src/mcp_coder/workflow_steps/rebase/checks.py`
- `tests/workflow_steps/rebase/test_checks.py`
- `tests/workflow_steps/rebase/test_command_toolkit_binding.py`

## WHAT

- Delete `_run_all_checks` and the `FixTexts` alias from `checks.py`.
- `checks.py` module docstring: one request per call (`_run_check`); the
  toolkit is loaded at the current checkout, so a baseline at `pre_sha` uses
  the old commit's toolkit. The loop that compares baseline and verification
  lives in `check_loop.py`.

## HOW

Search `src/` and `tests/` for `_run_all_checks` and `FixTexts` first; every
remaining hit must be one of the test files listed above.

## ALGORITHM

None: deletion plus test porting.

## DATA

Unchanged `_run_check` contract: `(set[FailureKey], fix_text)`.

## Tests (adjust first)

- `test_checks.py`: delete the `_run_all_checks` tests. Port any case not
  already covered by `TestRunCheck` (step 2), e.g. the action prefix of the
  keys or a `skipped` result, to `_run_check`.
- `test_command_toolkit_binding.py`:
  `test_run_all_checks_reports_keys_and_fix_texts` becomes a `_run_check`
  test: `_run_check(project, "check@standard")` returns
  `({"check: types"}, text)` with `"src/app.ts:2 type error TS2322"` in
  `text`.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`. Implement
> step 6 only. Port the `_run_all_checks` tests in
> `tests/workflow_steps/rebase/test_checks.py` and
> `tests/workflow_steps/rebase/test_command_toolkit_binding.py` to
> `_run_check` first, then delete `_run_all_checks` and `FixTexts` from
> `src/mcp_coder/workflow_steps/rebase/checks.py` and update its module
> docstring. Run the project's checks; all must pass. Make exactly one
> commit.
