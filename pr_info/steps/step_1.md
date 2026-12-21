# Step 1 — Limit test re-runs in the "Rebase Regression Fix" prompt

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
Implement this step only: first add the test asserts, then the prompt sentence.
Use the exact sentence from the summary. Run the project's checks, then
commit once.

## WHERE

- `tests/workflow_steps/rebase/test_prompt.py`
- `src/mcp_coder/prompts/prompts.md`, section `## Rebase Regression Fix`

## WHAT

No new functions. Test changes:

- New module constant after `_REGRESSION_HEADER`:

  ```python
  # Static template text: applies to every toolkit and every grant state.
  _TEST_SCOPE = (
      "When you re-run tests and the checks let you select them, run only the "
      "failing tests and the tests of the code you changed, not the full test "
      "suite, even if the project's rules ask for it."
  )
  ```

- `test_regression_fix_prompt_loads`: add `assert _TEST_SCOPE in prompt`
  (the loaded template).
- `test_rendered_prompt_inlines_fix_text_without_markers`: add
  `assert _TEST_SCOPE in prompt` (it renders with `_render([])`, i.e. a
  rendered prompt without grants).

## HOW

In the template code block, insert the sentence as its own line directly after
the `[test_filter]` line (before the blank line preceding "Regressions (new
failures ..."). Keep it on one line, so the test's single-line string matches
the rendered text. Do not change the first line of the template, the section
description or any placeholder.

## ALGORITHM

```
add _TEST_SCOPE constant + 2 asserts      -> tests fail
insert sentence after [test_filter] line  -> tests pass
```

## DATA

None. The rendered prompt is still a `str` from `_build_regression_fix_prompt`.

## Tests

`tests/workflow_steps/rebase/test_prompt.py`, `tests/prompts/` (the
toolkit-neutral and prompt-text tests). Slow or integration tests: none.

## Commit

`feat(rebase): limit test re-runs in the regression-fix prompt`
