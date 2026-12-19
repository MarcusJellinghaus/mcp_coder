# Step 7 — Workflow script and entry point (`core.py`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> Write the tests first, with the steps patched where `core.py` imports them,
> then the code. The script must not import git, GitHub, LLM or subprocess
> modules directly. One commit for this step.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/core.py` — new.
- `src/mcp_coder/workflows/analyse_issue/__init__.py` — export
  `run_analyse_issue_workflow` (`__all__`).
- `.importlinter` — add `mcp_coder.workflows.analyse_issue.core` to
  `source_modules` of `[importlinter:contract:workflow_scripts]`.
- `docs/architecture/workflows.md` — add `analyse_issue` to the list of
  workflows built this way (Purpose section).
- `tests/workflows/analyse_issue/test_core.py` — new.

## WHAT

```python
def analyse_issue(run: RunContext, *, start: IssueData) -> int
def run_analyse_issue_workflow(issue_number: int, project_dir: Path, provider: str,
                               mcp_config: str | None = None,
                               settings_file: str | None = None) -> int
```

`IssueData` is needed only as a type. The `workflow_scripts` contract counts
`TYPE_CHECKING` imports too, so `core.py` must not import it from
`mcp_coder.mcp_workspace_github`. Import it from `.steps` instead:
`from .steps import IssueData` — a direct import of `.steps` only. mypy runs
with `strict = true` (`no_implicit_reexport`), so `steps.py` must re-export
`IssueData` explicitly (step 5: `"IssueData"` in its `__all__`); a plain
import in `steps.py` is not enough.

## HOW

- `run_workflow` from `workflow_utils.runtime`; `functools.partial(analyse_issue, start=start)`.
- Pure helpers from `.body` (`run_kind`, `open_question_count`) and `.comments`
  (`find_last_read`, `new_answers`, `last_read`, `RunSummary`).
- Steps from `.steps` and `.finish`; `ANALYSE_ISSUE` from `.definition`.

## ALGORITHM

```python
def analyse_issue(run, *, start):
    require_trusted_body(run, start); require_valid_base_branch(run, start)
    comments = read_comments(run); has_summary, last_id = find_last_read(comments, token_user(run))
    kind = run_kind(start["body"], has_summary); require_known_layout(run, kind)
    answers = new_answers(comments, last_id, trusted_logins(run))
    linked = read_linked_issues(run, start); before = checkout_snapshot(run)
    result = analyse_with_llm(run, start, kind, answers, linked); after = checkout_snapshot(run)
    outcome = write_body(run, start, build_body(run, start, kind, result.draft))
    if outcome is WriteOutcome.CLOSED_OR_MOVED: return 0
    if outcome is WriteOutcome.BODY_CHANGED: post_rerun_notice(run); return finish(run)
    post_summary(run, RunSummary(...))   # see below
    return finish(run)
```

`RunSummary`: `answer_urls=[a["url"] for a in answers]`,
`comments_read=len(comments)`, `last_read_id=last_read(comments)`,
`open_questions=open_question_count(result.draft)`,
`questions_left_out=result.questions_left_out`, links from `linked`,
`checkout_changed = before != after or None in (before.status, after.status)`,
`other_base_branch = start.get("base_branch")` when it is set and differs from
`before.branch`, else None.

Entry:
```python
start = claim_issue(project_dir, issue_number)
if start is None: return 1
run = RunContext(project_dir=..., issue_number=issue_number, provider=...,
                 mcp_config=..., settings_file=..., update_issue_labels=True,
                 post_issue_comments=True, start_time=time.time(), definition=ANALYSE_ISSUE)
return run_workflow(run, partial(analyse_issue, start=start))
```

## DATA

- Exit codes: 0 written / body changed / closed or moved; `finish`'s rc;
  1 for a refused start or any abort.

## Tests (write first)

- Happy path: steps called in the order above; summary built with the
  answer URLs and `last_read_id`; returns `finish`'s rc.
- `BODY_CHANGED` → rerun notice, `finish`, no summary.
- `CLOSED_OR_MOVED` → returns 0, no notice, no summary, no `finish`.
- `claim_issue` returns None → exit 1, `run_workflow` not called.
- `require_trusted_body` raising `WorkflowAbort` → `run_workflow` reports it
  (patch `handle_workflow_failure`) → exit 1, no LLM call. The guard must
  return True: patching `definition.still_busy` has no effect, because the
  frozen `ANALYSE_ISSUE` holds its own reference. Patch `core.ANALYSE_ISSUE`
  with `dataclasses.replace(ANALYSE_ISSUE, abort_report_guard=lambda _r: True)`
  (or patch `IssueManager` where `definition.py` looks it up).
- Checkout changed / status None → `checkout_changed=True`; base branch
  differing from the checkout branch → `other_base_branch` set.
