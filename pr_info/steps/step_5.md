# Step 5 — Workflow comments: GitHub commands are not answers; rerun text

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only.
Write the tests first, then the code. Run the project's checks for the changed modules. One commit.

## Goal

- A comment whose stripped text is exactly a GitHub command (`/analyse`, `/approve`) never
  reaches the LLM as an answer.
- The "body changed during the run" comment names both ways to run again. The executor does
  not read the flag, so the text is fixed.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/comments.py`
- Tests: `tests/workflows/analyse_issue/test_comments.py`

## WHAT

```python
GITHUB_COMMANDS: frozenset[str] = frozenset({"/analyse", "/approve"})
"""Comments that are exactly one of these are commands, never answers."""

def new_answers(comments, last_read_id, trusted) -> list[CommentData]:  # signature unchanged
def rerun_comment(issue_number: int) -> str:                             # signature unchanged
```

## ALGORITHM

```
new_answers: keep c if
    is_trusted_author(...) and not is_bot_comment(c["body"])
    and c["body"].strip() not in GITHUB_COMMANDS

rerun_comment text:
    "The issue body changed while the analysis ran. Nothing was written. Please run it
     again: comment `/analyse` if it is switched on for this repository, or run
     `mcp-coder analyse-issue {N}`.\n\n{RERUN_MARKER}"
```

## HOW

- Only the comparison is exact: `"/analyse please"` or `"/analysed"` stays an answer.
- Update the `new_answers` docstring ("…not a GitHub command…").
- The summary's `comments_read` still counts the command comment (it comes from `unread`),
  and `last_read` still moves past it — unchanged.

## Tests (write first)

In `test_comments.py`:
- `new_answers` drops a trusted comment with body `"/analyse"`, `" /approve\n"`; keeps
  `"/analyse please"`.
- The existing rerun test: keep the `` `mcp-coder analyse-issue 1933` `` assertion, add
  `` `/analyse` `` and that the text still ends with `RERUN_MARKER`.

## DATA

`GITHUB_COMMANDS` is a module constant; #1935 adds `/analyse_auto` to it.
