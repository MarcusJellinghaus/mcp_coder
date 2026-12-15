# Step 3: Abort builder `handoff.review_abort`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`. Write `tests/workflows/review/test_review_abort.py` first, then add `review_abort` to `src/mcp_coder/workflows/review/handoff.py`. `_fail` stays in this step (step 4 removes it). Produce one commit.

## WHERE

- `src/mcp_coder/workflows/review/handoff.py`: add `review_abort`.
- New: `tests/workflows/review/test_review_abort.py`.

## WHAT

```python
def review_abort(
    config: ReviewConfig,
    reason: str,
    *,
    round_number: int | None = None,
    verdict: Verdict | None = None,
    details: str | None = None,
    exc: BaseException | None = None,
) -> WorkflowAbort: ...
```

It builds the abort and reports nothing itself. The caller raises it (`raise review_abort(...) from exc`).

## HOW

- Import `WorkflowAbort` from `mcp_coder.workflow_utils.failure_handling`.
- Reuse `_FAIL_REASONS`, `exception_summary`, `comment_safe` and `BRANCH_MOVED_NEXT_STEP` exactly as `_fail` does today.
- The traceback is logged on this module's logger (`handoff`), so `test_exception_traceback_is_logged_once` keeps holding once step 4 wires it in.
- The `branch_moved` Next step goes only into `fields`, not into `next_step`, so the banner gets no `Next step:` line.

## ALGORITHM

```
message = f"{config.name} review failed: {reason}"
summary = exception_summary(exc) if exc else None
if summary: logger.error("%s: %s", message, summary, exc_info=exc); message += f": {summary}"
category, sentence = _FAIL_REASONS.get(reason, _FAIL_REASONS["general"])
error = details or (comment_safe(summary) if summary else sentence)
stage = display_name (+ f", round {round_number}" when given); next_step only for branch_moved
return WorkflowAbort(reason, "Review", message, fields=(("Category", category), ("Stage", stage),
    ("Error", error), ("Verdict", verdict.decision if verdict else None), ("Next step", next_step)))
```

## DATA

- `WorkflowAbort.reason` is `reason` as given; the runtime maps unknown reasons to the `general` label.
- `WorkflowAbort.stage` is `"Review"` (the banner Stage); `next_step` is `None`.
- `fields` is a tuple of 5 `CommentField`s. A `None` value removes that label in the runtime merge.

## Tests (`test_review_abort.py`, write first)

Render through the runtime:
- Build `RunContext(..., start_time=100.0, definition=review_definition(config))`.
- Patch `mcp_coder.workflow_utils.runtime.time` with `SimpleNamespace(time=lambda: 175.0)` and `failure_handling.handle_workflow_failure` with a `MagicMock`.
- Unset `BUILD_URL`, and patch `failure_handling._branch_head` → `("feat", "abc1234")`; the review `conftest` already does this autouse.
- Call `run_workflow(run, script)`, where `script` raises the abort. Read the comment from `net.call_args.args[1]` and the `WorkflowFailure` from `args[0]`.

Port every case of `test_handoff_fail.py` with the same expected lines:
- In-loop `ci`, round 3, verdict `tasks`, impl lane: exact lines `## ❌ Implementation Review Failed`, `**Category:** CI failed`, `**Stage:** Implementation Review, round 3`, `**Error:** CI is still red after the review`, `**Branch:** feat @ abc1234`, `**Verdict:** tasks`, `**Elapsed:** 1m 15s`.
- `details` replaces the reason sentence; `details=None` falls back to the sentence.
- Pre-loop `round_number=None`: Stage is the lane name, with no Verdict line.
- Unknown reason: Category `General` and the general sentence.
- `auth` with `LLMAuthError(AUTH_MESSAGE)`: Category `Auth`, and the Error line contains `AUTH_HINT` exactly once.

New cases:
- Banner: `failure.stage == "Review"`, `failure.message == "review-plan review failed: general"`, `failure.category == "plan_review_failed"`, `failure.next_step is None`.
- `branch_moved` on the impl lane: the comment has `**Next step:** … Then set \`status-17:code-review-bot\`.`, `failure.next_step is None`, and `failure.category == "code_review_ci"`.
- With `exc`: the message ends with `": <exception summary>"`, and exactly one record with `exc_info` is on the `handoff` logger.

Leave `test_handoff_fail.py` in place in this step.
