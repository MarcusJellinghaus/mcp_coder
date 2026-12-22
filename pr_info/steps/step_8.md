# Step 8 — Review rule: the bot and the hub refuse open reviews and an unreadable review state

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`: move the review judgement into `check_merge` (always on), add the exit flag `failed` to `MergeOutcome`, and map the new reasons in the bot, the hub and `merge-pr`. This is the issue's behaviour change (part 3), in its own commit. Tests first.

## WHERE

- `src/mcp_coder/workflow_steps/merge_check.py`
- `src/mcp_coder/workflow_steps/merge.py`
- `src/mcp_coder/workflow_steps/merge_finish.py`
- `src/mcp_coder/hub/core/actions/merge.py`
- `src/mcp_coder/cli/commands/merge_pr.py`
- Tests: `tests/workflow_steps/test_merge_check.py`, `test_merge.py`, `test_merge_reasons.py`, `test_merge_alerts.py`, `test_merge_finish.py`, `tests/hub/core/actions/test_merge.py`, `test_merge_pr.py`, `tests/cli/commands/test_gh_tool_merge_pr.py`, `tests/workflows/fix_ci/test_output_lines.py`

## WHAT

```python
# merge.py
_EXIT_1_LABELS = frozenset({"pr_merge_conflict", "merge_failed"})   # moved from merge_finish.py

@dataclass(frozen=True)
class MergeOutcome:
    label_id: str
    comment_fields: tuple[CommentField, ...] = ()
    reason: MergeReason | None = field(default=None, compare=False)
    rate_limit_reset: datetime | None = field(default=None, compare=False)
    failed: bool | None = field(default=None, compare=False)     # new: explicit exit-1 flag

    @property
    def exit_failure(self) -> bool:
        """The explicit flag when set, else whether the label is an exit-1 label."""

# hub/core/actions/merge.py
class _HubMerge(NamedTuple):
    ...
    detail: str | None = None      # new: review read error
```

## HOW

- `check_merge`: after the mergeable state, before the head check, judge `gate.feedback` (the gate always reads feedback before `clear`; `assert gate.feedback is not None  # noqa: S101  # nosec B101`, as `merge-pr` does today).
  - `review_block` returns `threads` / `changes_requested` → return `MergeCheck(reason, feedback=..., mergeable_state=...)`. `check_merge` logs nothing of its own (step 5's docstring stays true); the bot logs the OUTPUT line (see `_check_outcome`).
  - `review_read_failed` → `MergeCheck("review_read_failed", exception_summary(feedback["unavailable"]["threads"]), ...)`.
  - A rate limit in the `threads` / `comments` section raises out of `check_merge` (from `review_block`). The bot and the hub map it to `rate_limited` in their exception handlers; `merge-pr` exits 2 with nothing on stdout.
- `merge-pr` `_decide`: remove the interim second review judgement from step 5. The check's `threads`, `changes_requested` and `review_read_failed` map through the token map. The first review read before the CI wait stays.
- Bot `_check_outcome`:
  - `threads`, `changes_requested` → log one OUTPUT line, `"Auto-merge: PR #%d has unresolved review threads — not merging"` or `"Auto-merge: PR #%d has a changes-requested review — not merging"` (`_check_outcome` gets the PR number as a parameter), then `MergeOutcome("pr_created", reason=...)`, exit 0, no comment.
  - `review_read_failed` → `MergeOutcome("pr_created", (("Stage", "Auto-merge review check"), ("Error", detail)), reason="review_read_failed", failed=True)`.
- `merge_finish.py`:
  - `finish_merge_outcome` returns `rc or (1 if outcome.exit_failure else 0)`.
  - `finish_auto_merge` logs the banner when `outcome.exit_failure` (category `outcome.label_id`, so `pr_created` for an unreadable review state).
  - Import `_EXIT_1_LABELS` nowhere else; update both docstrings.
- Hub `_REASON_TEXT` additions: `threads` → `"open review threads — not merged"`, `changes_requested` → `"changes requested — not merged"`. `_merge_chain` returns `_HubMerge("review_read_failed", detail=check.detail)` and `_message` renders `f"review state could not be read: {detail} — not merged"`. No label, no comment: only `merged` / `merge_failed` write.
- Update the docstrings of `check_merge`, `run_auto_merge`, `MergeOutcome` and the hub module.

## ALGORITHM

```
check_merge (after the mergeable state):
  review = review_block(gate.feedback)          # raises on a rate limit
  if review == "review_read_failed": return MergeCheck(review, exception_summary(threads_error), gate.feedback, state)
  if review is not None: return MergeCheck(review, feedback=gate.feedback, mergeable_state=state)   # no log here
  head check, ready (unchanged)
```

## DATA

- New outcomes: bot `pr_created` with reason `threads` / `changes_requested` (exit 0) or `review_read_failed` (comment, exit 1, banner). Hub `ok=False` with the new texts.
- `MergeOutcome("merge_failed")` without a flag → exit 1; `MergeOutcome("pr_created")` without a flag → exit 0.

## TESTS

Write first:
- `test_merge_check.py`: unresolved thread → `threads`; changes requested → `changes_requested`; `unavailable["threads"]` non-rate-limit → `review_read_failed` with detail; rate limit in `threads` or `comments` raises; review blocks before the head check (head moved and threads → `threads`); `judge_mergeable` state still wins over review (`dirty` + threads → `dirty`); `check_merge` logs no OUTPUT line.
- `test_merge.py` / `test_merge_reasons.py` (bot through `run_auto_merge`, gate scripted with the feedback):
  - threads / changes requested → `pr_created`, reason set, no fields, no merge, the OUTPUT line logged once by `merge`;
  - unreadable threads → `pr_created`, reason `review_read_failed`, fields with Stage and Error, `failed=True`;
  - rate limit in the review read → `pr_created` / `rate_limited` with reset.
- `test_merge_finish.py`:
  - `pr_created` with `failed=True` → rc 1, banner with category `pr_created`, label `pr_created` written, comment posted;
  - `MergeOutcome("merge_failed")` and `MergeOutcome("pr_merge_conflict")` without a flag → rc 1 (existing cases);
  - `pr_created` without a flag → rc 0, no banner.
- Hub `test_merge.py` / `test_merge_pr.py`: `check_merge` → `threads` / `changes_requested` / `review_read_failed` → `ok=False` with the new texts, `finish_merge_outcome` not called; a raised rate limit from the check → the rate-limit text.
- `test_merge_alerts.py`: the rewritten `test_other_unavailable_sections_merge` case (parametrized over `threads` / `comments`): the `threads` variant now expects `review_read_failed` and no merge; the `comments` variant still expects a merge. Rename the case if its name no longer fits.
- `tests/workflows/fix_ci/test_output_lines.py`: the feedback dict the real alert gate reads (`get_pr_feedback.return_value`) gets `"unresolved_threads": []` and `"changes_requested": []`, so `review_block` does not raise `KeyError`; the asserted output lines stay.
- `test_gh_tool_merge_pr.py`: existing review tokens stay (`threads`, `changes-requested`, `review-read-failed`, rate limit → exit 2 with empty stdout); the review judgement of the second read now comes from the check (patched gate feedback). Step 3's test still passes.
- Slow / integration tests: `tests/hub/ui/test_merge_ui.py` (`hub_ui_integration`, local only).
