# Step 2 — The workflow runtime (`workflow_utils/runtime.py`)

## LLM prompt

> Read `pr_info/steps/summary.md` (design and rules), then implement
> `pr_info/steps/step_2.md`. Step 1 (`WorkflowAbort`, `run_guarded(on_abort=…)`) is
> done. Write the tests first, then the implementation. Change only the files listed in
> this step. Finish with all checks passing; one commit.

## WHERE

- `src/mcp_coder/workflow_utils/runtime.py` (new)
- `tests/workflow_utils/test_runtime.py` (new)

## WHAT

```python
CommentParts = tuple[list[CommentField], str | None]  # (extra fields, extra section)


@dataclass(frozen=True)
class WorkflowDefinition:
    display_name: str                       # comment title, e.g. "Planning"
    busy_label_id: str                      # label held while the workflow runs
    failure_labels: Mapping[str, str]       # reason -> label id; must contain "general"
    step_texts: Mapping[str, str]           # step key -> str.format template
    success_label_id: Callable[[Path], str] | None = None
    failed_parts: Callable[["RunContext", str], CommentParts] | None = None
    crashed_parts: Callable[["RunContext"], CommentParts] | None = None
    end_line: Callable[[object, float], str] | None = None


@dataclass(frozen=True)
class RunContext:
    project_dir: Path
    issue_number: int | None
    provider: str
    mcp_config: str | None
    settings_file: str | None
    update_issue_labels: bool
    post_issue_comments: bool
    start_time: float
    definition: WorkflowDefinition


def log_step(definition: WorkflowDefinition, key: str, /, **values: object) -> None: ...

def run_workflow(run: RunContext, script: Callable[[RunContext], object]) -> int: ...

def _finish(run: RunContext, result: object) -> int: ...          # success path
def _report_abort(run: RunContext, abort: WorkflowAbort) -> None: ...  # on_abort hook
```

## HOW

- Imports: `from mcp_coder.workflow_utils import failure_handling` and call
  `failure_handling.run_guarded`, `failure_handling.build_failure_comment` and
  `failure_handling.handle_workflow_failure` **through the module**: existing tests
  patch `mcp_coder.workflow_utils.failure_handling.handle_workflow_failure`.
  Import `WorkflowAbort`, `WorkflowFailure`, `CommentField` by name.
- `from mcp_coder.workflow_utils.label_transitions import apply_final_label` by name:
  tests patch `mcp_coder.workflow_utils.runtime.apply_final_label`.
- `import time` at module level (tests patch `mcp_coder.workflow_utils.runtime.time`).
- `log_step` logs `logger.log(OUTPUT, "%s", text)`; user text (e.g. an issue title) is
  only ever a format **value**, never part of the template.
- `run_workflow` keeps no state and never resets `run.start_time`.
- Module docstring: what the runtime owns (step line format, success label, end
  line, failure path) and that scripts / steps own nothing of it.
- The int return rule is **not** implemented here (summary, "Deliberately not in this
  PR"); the `run_workflow` docstring says any return value counts as success.

## ALGORITHM

```
run_workflow(run, script):
    d = run.definition
    build_comment = (lambda _outcome: d.crashed_parts(run)) if d.crashed_parts else None
    return failure_handling.run_guarded(lambda: _finish(run, script(run)),
        project_dir=run.project_dir, from_label_id=d.busy_label_id,
        general_category=d.failure_labels["general"], workflow_title=d.display_name,
        build_comment=build_comment, update_issue_labels=run.update_issue_labels,
        post_issue_comments=run.post_issue_comments, issue_number=run.issue_number,
        on_abort=lambda abort: _report_abort(run, abort))

_finish(run, result):
    if d.success_label_id and run.update_issue_labels:
        args = (run.project_dir, d.busy_label_id, d.success_label_id(run.project_dir))
        rc = apply_final_label(*args) if run.issue_number is None else apply_final_label(*args, run.issue_number)
        if rc: return rc                                  # no end line
    if d.end_line: logger.log(OUTPUT, "%s", d.end_line(result, time.time() - run.start_time))
    return 0

_report_abort(run, abort):
    elapsed = time.time() - run.start_time
    fields, extra = d.failed_parts(run, abort.reason) if d.failed_parts else ([], None)
    comment = failure_handling.build_failure_comment(run.project_dir, title=d.display_name, kind="Failed",
        fields=[("Stage", abort.stage), ("Error", abort.message), *fields], elapsed=elapsed, extra_section=extra)
    failure = WorkflowFailure(category=d.failure_labels.get(abort.reason, d.failure_labels["general"]),
        stage=abort.stage, message=abort.message, elapsed_time=elapsed)
    failure_handling.handle_workflow_failure(failure, comment, run.project_dir, from_label_id=d.busy_label_id,
        update_issue_labels=run.update_issue_labels, post_issue_comments=run.post_issue_comments,
        issue_number=run.issue_number)
```

`handle_workflow_failure` is called with the same argument shape as `run_guarded`'s
net: `failure` and the comment positional, everything else by keyword.

## DATA

- `run_workflow` → `0` on success, the label rc (`1`) when the success label fails,
  `1` on a `WorkflowAbort` or a netted exception; `SystemExit` is re-raised.
- `apply_final_label` gets 3 positional args when `issue_number` is `None`, 4 when set.

## Tests first (`tests/workflow_utils/test_runtime.py`)

Use a small fake definition (`display_name="Test"`, `busy_label_id="busy"`,
`failure_labels={"general": "g_failed", "prereq": "g_prereq"}`), a `RunContext` with
`start_time=1000.0`, patch the module `mcp_coder.workflow_utils.runtime.time`
(`mock_time.time.return_value = 1605.0`),
`failure_handling._branch_head` (`("feat", "abc1234")`) and
`failure_handling.handle_workflow_failure`.

1. `log_step` logs the formatted text at OUTPUT; a value containing `{x}` or `%s`
   is logged literally; `log_step(d, "k", key="v")` works (positional-only).
2. Success: script returns `None`, success rule set, `update_issue_labels=True`,
   `issue_number=7` → `apply_final_label(project_dir, "busy", "<rule result>", 7)`,
   end line logged at OUTPUT with `end_line(None, 605.0)`, rc 0.
3. `issue_number=None` → `apply_final_label` called with 3 positional args.
4. `update_issue_labels=False` or `success_label_id=None` → no label call, end line
   still logged, rc 0.
5. Label rc 1 → returns 1, no end line, `handle_workflow_failure` not called.
6. `end_line=None` → no OUTPUT line.
7. Script raises `WorkflowAbort("prereq", "Stage X", "msg")` → rc 1;
   `handle_workflow_failure` called once; `failure.category == "g_prereq"`,
   `failure.elapsed_time == 605.0`; comment starts `"## ❌ Test Failed\n"` and contains
   `**Stage:** Stage X`, `**Error:** msg`, `**Branch:** feat @ abc1234`,
   `**Elapsed:** 10m 5s`; kwargs `from_label_id="busy"`, both flags,
   `issue_number` passed through; no success label, no end line.
8. Unknown reason (`"auth"`) → category `g_failed`.
9. `failed_parts` receives `(run, reason)`; its fields and extra section appear in the
   comment (extra section after one blank line).
10. Script raises `RuntimeError` → rc 1, comment starts `"## ❌ Test Crashed"`, category
    `g_failed`, `crashed_parts` output included when set.

## Done when

- Tests pass; every runtime function at C901 ≤ 3; nothing imports the runtime yet.
