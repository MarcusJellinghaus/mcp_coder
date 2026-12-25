# Step 2 — fix-conflict wording for check problems

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 (`RebaseOutcome.check_problem`) is done. Write the tests first, then the code. Leave
`PLAIN_REASONS` and `comment_reason` unchanged. One commit.

## WHERE

- `src/mcp_coder/workflows/fix_conflict/steps.py`

## WHAT

- Module constant:
  ```python
  # Verdict and Reason when the LLM rebase stopped on its checks; the branch was reset.
  CHECK_PROBLEM_TEXTS: dict[str, tuple[str, str]] = {
      "could_not_run": (
          "checks could not run, branch reset",
          "checks could not run after the LLM rebase",
      ),
      "still_failing": (
          "checks still fail, branch reset",
          "checks still fail after the LLM's fixes",
      ),
  }
  ```
- `verdict_for(state, outcome)`: on `state == "dirty"`, return the table's verdict when
  `outcome.check_problem` is set, else `"still conflicting"`. Other branches unchanged.
- `verdict_abort(verdict, outcome, branch)`: when `outcome.check_problem` is set,
  - Reason field = the table's reason;
  - message = `f"{verdict} - {reason}"`, plus `f" - {outcome.llm_detail}"` when set.
  Otherwise unchanged (`comment_reason` / `plain_reason`). Files label, Base, LLM rebase and Next
  step fields unchanged.

## HOW

No new imports. The texts never claim that the conflicts were resolved.

## ALGORITHM (verdict_abort, changed part)

```
texts = CHECK_PROBLEM_TEXTS.get(outcome.check_problem or "")
if texts: reason = texts[1]; plain = f"{reason} - {detail}" if detail else reason
else:     reason = comment_reason(outcome); plain = plain_reason(outcome, branch)
fields Reason = None if outcome.ok else reason
message = verdict if outcome.ok else f"{verdict} - {plain}"
```

## DATA

Unchanged return types: `verdict_for -> str | None`, `verdict_abort -> WorkflowAbort`.

## TESTS

- `tests/workflows/fix_conflict/test_core.py`: new parametrized cases in
  `test_unresolved_outcomes_go_to_pr_merge_conflict` (or a new test) for `dirty` with
  - `RebaseOutcome("conflict", ..., llm_detail="Verification checks failed to run: timeout; pre-rebase state restored", check_problem="could_not_run")`
  - `RebaseOutcome("conflict", ..., llm_detail="Baseline checks failed to run: ...", check_problem="could_not_run")`
  - `RebaseOutcome("rebase_failed", ..., llm_detail="2 unfixed regression(s); pre-rebase state restored", check_problem="still_failing")`

  Each: status-74 (`pr_merge_conflict`), exit 1, Verdict and Reason use the table texts, the
  failure message starts with the verdict and contains the reason, and neither the comment's
  Verdict/Reason nor the message contains "still conflicting" or "rebase stopped on conflicts".
- Existing cases without `check_problem` stay unchanged.
- `tests/workflows/fix_conflict/test_steps.py`:
  - `test_verdict_for`: add `("dirty", <outcome with check_problem="could_not_run">, "checks could not run, branch reset")`
    and the same for `"still_failing"`;
  - next to the `test_verdict_abort_*` tests: one test per `check_problem` value — Reason field
    is the table's reason, the message is `"<verdict> - <reason> - <llm_detail>"`, the Files
    label/Base/LLM rebase fields are unchanged, and neither contains "rebase stopped on conflicts".
- `tests/workflows/fix_conflict/test_output_lines.py`:
  `test_conflict_then_llm_failed_line_set` (real engine → fallback → verdict, the end-to-end check
  that the new wording reaches the log message) now expects
  `"Error: checks still fail, branch reset - checks still fail after the LLM's fixes - 1 unfixed regression(s); pre-rebase state restored"`
  instead of `"Error: still conflicting - rebase stopped on conflicts - ..."`.
- Integration tests: none.
