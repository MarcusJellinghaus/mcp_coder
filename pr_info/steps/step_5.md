# Step 5 — End-sequence plumbing: the read-back issue, the final-label target, the summary line

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`. Write or update the tests first, then
make them pass. Change nothing outside this step. Finish with one commit.

Behaviour of both modes stays as it is; this step only makes the data available for step 6.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/finish.py`
- `src/mcp_coder/workflows/analyse_issue/comments.py`
- `src/mcp_coder/workflows/analyse_issue/core.py` (adapt to the new `write_body` return)
- Tests: `test_finish.py`, `test_comments.py`, `test_core.py`

## WHAT

```python
# finish.py
def write_body(run: RunContext, start: IssueData, new_body: str) -> tuple[WriteOutcome, IssueData]:
    """... Returns the outcome and the issue as last read: the read-back after a
    verified write (WRITTEN), else the read before writing."""

def finish(run: RunContext, label_id: str = SUCCESS_LABEL_ID) -> int:
    return apply_final_label(run.project_dir, run.definition.busy_label_id, label_id, run.issue_number)

# comments.py
@dataclass(frozen=True)
class RunSummary:
    ...existing fields...
    approval_line: str | None = None   # auto mode: approved / not approved line

# summary_comment(): append summary.approval_line (when set) as the last line before the marker block
```

`core.py`: `outcome, _written = write_body(...)`; the rest is unchanged. The variable is used in step 6.

## Tests first

- `test_finish.py`:
  - WRITTEN returns the read-back issue (the second `get_issue_or_raise` value).
  - CLOSED_OR_MOVED and BODY_CHANGED return the first read.
  - `finish(run, "awaiting_planning")` passes that target to `apply_final_label`.
  - The default stays `SUCCESS_LABEL_ID`.
- `test_comments.py`: the line appears before the marker when set; the comment is unchanged when it is None.
- `test_core.py`: the `write_body` fixture default becomes `(WriteOutcome.WRITTEN, _issue())`; adapt the
  BODY_CHANGED / CLOSED_OR_MOVED tests to tuples.

## DATA

`write_body -> (WriteOutcome, IssueData)`; `RunSummary.approval_line: str | None`.
