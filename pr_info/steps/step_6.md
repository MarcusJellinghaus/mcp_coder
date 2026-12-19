# Step 6 — End sequence, comments, final label, abort guard (`finish.py`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Write the tests first, with `IssueManager` and the helpers patched where
> `finish.py` imports them, then the code. One commit for this step.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/finish.py` — new.
- `src/mcp_coder/workflows/analyse_issue/definition.py` — add `still_busy` and
  set `abort_report_guard=still_busy`. It lives in `definition.py` (like
  `create_plan`'s `failed_parts`, which reads git) because `finish.py` and
  `steps.py` import the label constants from `definition.py`; defining it in
  `finish.py` would make an import cycle.
- `tests/workflows/analyse_issue/test_finish.py` — new.
- `tests/workflows/analyse_issue/test_definition.py` — new: `still_busy` and
  `ANALYSE_ISSUE.abort_report_guard` (tests mirror `definition.py`).

## WHAT

```python
# finish.py
class WriteOutcome(Enum): WRITTEN, BODY_CHANGED, CLOSED_OR_MOVED

def write_body(run: RunContext, start: IssueData, new_body: str) -> WriteOutcome
def post_summary(run: RunContext, summary: RunSummary) -> None
def post_rerun_notice(run: RunContext) -> None
def finish(run: RunContext) -> int

# definition.py
def still_busy(run: RunContext) -> bool
def busy_label_name() -> str   # label name of BUSY_LABEL_ID from labels.json
```

## HOW

- `IssueManager(run.project_dir)`: `get_issue_or_raise`, `edit_issue`,
  `add_comment`; `evaluate_body_trust`; `normalize_line_endings` from
  `mcp_coder.utils.fs`; `apply_final_label` from `label_transitions`;
  busy label name from the label lookups.
- `post_rerun_notice` is a notice step: logs a warning when `add_comment`
  raises or returns `id == 0`, never raises.
- `finish` is a terminal outcome step:
  `apply_final_label(run.project_dir, BUSY_LABEL_ID, SUCCESS_LABEL_ID, run.issue_number)`.

## ALGORITHM

`write_body`:
```
fresh = get_issue_or_raise(n)                     # error -> abort "Could not read the issue before writing"
if fresh.state != "open" or busy name not in fresh.labels: return CLOSED_OR_MOVED
if fresh.body != start.body: return BODY_CHANGED   # raw comparison, CRLF included
trust = evaluate_body_trust(mgr, fresh)            # rate limit / not TRUSTED -> abort, no write
mgr.edit_issue(n, body=new_body)                   # result ignored; exception -> abort AFTER_WRITE
check = get_issue_or_raise(n)                      # error -> abort AFTER_WRITE
if normalize_line_endings(check.body) != normalize_line_endings(new_body): abort AFTER_WRITE
return WRITTEN
```
`AFTER_WRITE` message: "The issue body may already be updated; check it before running again".

`post_summary`: `add_comment(n, summary_comment(summary))`; exception or
`id == 0` → abort AFTER_WRITE-style message "The body was updated but the
summary comment could not be posted".

`still_busy`: `get_issue_or_raise`; open and busy label present → True;
otherwise False; any exception → True (report the abort as usual).

## DATA

- `WriteOutcome` drives the script's three branches (step 7).

## Tests (write first)

- `write_body`: closed / other label → `CLOSED_OR_MOVED`, no edit; body changed
  (also a CRLF-only change) → `BODY_CHANGED`, no edit; untrusted or rate limit
  at the second check → `WorkflowAbort`, no edit; `edit_issue` returning an
  empty issue but the re-read matches (with LF vs CRLF) → `WRITTEN`; re-read
  differs or fails → `WorkflowAbort` with the "may already be updated" text.
- `post_summary`: `id == 0` and exception → `WorkflowAbort`.
- `post_rerun_notice`: failure only logs.
- `finish` returns `apply_final_label`'s rc with the two label ids.

In `test_definition.py`:
- `still_busy`: closed → False; other status → False; read error → True.
- `ANALYSE_ISSUE.abort_report_guard is still_busy`.
