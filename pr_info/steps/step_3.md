# Step 3 — Strip PR bodies

See `pr_info/steps/summary.md` for context. Requires step 1.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
> Implement step 3 only, test first. Add the tests to
> `tests/workflow_steps/test_pr_description.py`, then apply
> `strip_claude_footers` to the body in `parse_pr_summary`
> (`src/mcp_coder/workflow_steps/pr_description.py`). Don't strip the title.
> Run pylint, mypy, pytest and lint-imports and fix all issues.

## WHERE

- `src/mcp_coder/workflow_steps/pr_description.py` (`parse_pr_summary`)
- `tests/workflow_steps/test_pr_description.py`

## WHAT

`parse_pr_summary(llm_response: str) -> tuple[str, str]`. The signature is
unchanged.

## HOW

- Import:
  `from mcp_coder.workflow_utils.commit_operations import strip_claude_footers`.
  `workflow_steps/commit.py` already imports this module, so no import contract
  changes.
- Strip directly before the final fallback, after the
  `if not body_content:` branch:
  ```python
  body_content = strip_claude_footers(body_content)
  # Final fallbacks
  title = title_match or "Pull Request"
  body = body_content or "Pull Request"
  ```
- Don't strip right after extracting `BODY:`. An all-trailer body would then
  fall into the "no BODY found" branch, which uses the full response unstripped.

## ALGORITHM

```
extract title / body as today
body_content = strip_claude_footers(body_content)
body = body_content or "Pull Request"
```

## DATA

Returns `(title, body)`:
- `title` is unchanged;
- `body` has its trailing Claude lines removed, or is `"Pull Request"` if
  nothing is left.

## Tests (write first)

Add `parse_pr_summary` to the imports and a new class `TestParsePrSummaryFooters`.

1. `test_strips_pr_footer_from_body`
   - Response:
     `"TITLE: feat(x): t\nBODY:\n## Summary\nDone.\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\nhttps://claude.ai/code/session_abc"`.
   - Assert the body is `"## Summary\nDone."`.
   - Assert the title is `"feat(x): t"`.
2. `test_all_trailer_body_falls_back`
   - Response:
     `"TITLE: feat(x): t\nBODY:\nCo-Authored-By: Claude <noreply@anthropic.com>"`.
   - Assert the body is `"Pull Request"`.
   - Assert the title is `"feat(x): t"`.
