# Workflows: scripts, steps and the workflow runtime

Paths are relative to `src/mcp_coder/`.

## Purpose

A workflow script reads like the process it runs: the step order and the business decisions, nothing else. Failure reporting, labels, end lines and the safety net live one layer down, in the workflow runtime. `create_plan`, `review` (`workflows/review/`), `implement`, `fix_ci`, `fix_conflict`, `create_pr` and `analyse_issue` are built this way.

## Layers

| Layer | Where (`create_plan`) | Contains |
|---|---|---|
| Workflow script | `workflows/create_plan/core.py` | Step order and business decisions, plus the public entry point |
| Workflow definition | `workflows/create_plan/definition.py` | The workflow's data: title, busy label, failure-reason → label table, success-label rule, step texts, comment parts, end line |
| Workflow-specific steps | `workflows/create_plan/steps.py` | Step wrappers: take the run context, call a technical helper, return a result or raise `WorkflowAbort` |
| Technical helpers | `workflows/create_plan/prerequisites.py`, `prompts.py`, `workflow_steps`, `workflow_utils` | The actual work; never receive the run context |
| Shared steps | `workflow_steps/commit.py` | Steps two workflows need identically, e.g. `require_formatter_config` |
| Workflow runtime | `workflow_utils/runtime.py` | `RunContext`, `WorkflowDefinition`, `log_step`, `run_workflow`, `run_workflow_result` |
| Abort type | `workflow_utils/failure_handling.py` | `WorkflowAbort` (+ `from_llm_error`), the `WorkflowAbort` branch of `run_guarded` |

The script after the change:

```python
def create_plan(run: RunContext) -> None:
    require_clean_tree(run)
    issue = require_issue(run)
    checkout_issue_branch(run, issue)
    require_formatter_config(run)
    create_pr_info(run)
    plan_with_llm(run, issue)
    require_plan_files(run)
    commit_and_push(run, f"add plan for issue #{run.issue_number}")
```

## Two step tiers

- **Technical helpers** do the work (git, GitHub, LLM, files). They never receive the run context. They may raise `WorkflowAbort` when that is the simplest contract — the prompt chain (`run_planning_prompts`) returns `None` or raises, and logs steps 4–6 itself through `log_step(CREATE_PLAN, …)`.
- **Step wrappers** (`steps.py`) take the run context, call one helper, translate its outcome: return the result the script needs, or raise `WorkflowAbort` with the reason, stage and message.

Rebasing is a technical helper package: `workflow_steps/rebase/` (git-only rebase, LLM rebase engine, git-only-then-LLM fallback) returns one result type, `RebaseOutcome`, and never raises `WorkflowAbort`. Its public names are the re-exports of `workflow_steps/rebase/__init__.py`. `cli/commands/rebase.py` (`mcp-coder rebase`) is a script without the runtime: it calls `run_llm_rebase` and maps the outcome to exit code 0 (ok), 1 (`needs_human`) or 2 (any other failure).

## Contracts

- **Step** — returns its result or raises `WorkflowAbort(reason, stage, message, next_step=None, *, fields=())`. Never returns an exit code, never touches labels or comments — except *terminal outcome steps* (review's `finish_dismissed`, `hand_off`), which return the run's exit code and may set the final label or post a hand-off comment; the script returns that rc (see [Script return value](#script-return-value)). Raises only after the helper's `log_phase` block has ended, so the phase end line comes before the failure report (`commit_and_push`, `require_formatter_config`).
- **Terminal outcome steps** — end the run with an rc that the script returns; the runtime then adds no success label and no end line (#1888). Shared: `auto_merge_after_fix(run, branch)` (`workflow_steps/merge_finish.py`) resolves the issue, auto-merges and returns `finish_auto_merge`'s rc.
- **Notice steps** — post a comment and let the run continue; they set no label and never raise `WorkflowAbort`. Besides terminal outcome steps, the only steps allowed to touch comments. Shared: `post_branch_moved_notice(run, *, issue_number, stage, llm_detail)` (`workflow_steps/notices.py`) posts the branch-moved "Failed" comment with the definition's `display_name` as title.
- **Script** — every business decision is a visible line or `if`. No git, GitHub, LLM or subprocess imports: the `workflow_scripts` contract in [`.importlinter`](../../.importlinter) checks direct imports only (the steps below legitimately import them). Add each converted script to its `source_modules`. A script may open a phase (`log_phase`) around a loop body (review's `review_round`); an abort escaping that phase ends it with `error`, and the runtime's `failure_comment` phase follows the loop phase's end line.
- **Definition** — one frozen `WorkflowDefinition`:
  - `display_name` (comment title), `busy_label_id`;
  - `failure_labels`: reason → label ID; must contain `general`, which unknown reasons map to;
  - `crash_label_id`: label for a crash; defaults to `failure_labels["general"]`, never used for an abort;
  - `abort_report_guard(run)`: optional; called before an abort is reported. `False` means the issue moved on (closed or another status): the abort is only logged, with no label and no comment. Crashes are not guarded;
  - `success_label_id`: rule from the project dir to the success label; may be `None`, then the script sets the final label;
  - `step_texts`: key → `str.format` template;
  - `failed_parts(run, reason)` / `crashed_parts(run)`: extra comment fields and an optional extra section;
  - `end_line(result, elapsed)`.
- **Run context** — one frozen `RunContext` (project dir, issue number, provider, MCP config, settings file, label/comment flags, start time, definition, `auto_merge` — default `False`), passed to every step wrapper. No closures.
- **Step lines** — the step that opens a section logs its line via `log_step(definition, key, **values)`; the script logs nothing. User text (an issue title) is a format value, never part of the template. Step lines must keep matching `SECTION_PATTERN` in `tests/section_pattern.py`.
- **Runtime** (`run_workflow(run, script)`) — owns the step line format, the success label, the end line, the "Failed" comment and label on `WorkflowAbort`, and the `run_guarded` crash net ("Crashed", crash label, `SystemExit` re-raised) on any other escape. When the definition's `abort_report_guard` returns `False`, the abort is only logged and the exit code stays `1`. A failed success label returns its rc and logs no end line; an `int` return is the exit code (see [Script return value](#script-return-value)). `run_workflow_result(run, script)` does the same and returns `(exit code, script result)`, the result `None` when the script did not return (abort or crash); it hands a result over between two runtime calls. `create_pr` makes two: phase A (`create_pr`, definition `PHASE_A`) returns a `PhaseAResult` with the issue number; phase B (`post_creation_checks`) runs under `PHASE_B = dataclasses.replace(PHASE_A, crash_label_id="pr_created")`, so a crash after the PR exists sets `pr_created`. Phase B runs only when phase A's exit code is 0.
- **Failed comment fields** — three layers merged by label, later layers winning:
  1. `Stage` / `Error` / `Next step` from the abort;
  2. `failed_parts(run, reason)`;
  3. `abort.fields`.

  A `None` value removes the label, e.g. `("Stage", None), ("Error", None)`. Fields are sorted by `FIELD_ORDER`. `Branch`, `Elapsed` and `Build` are added by `build_failure_comment`; fields cannot override or remove them. The label merge applies only to "Failed" comments: `crashed_parts` fields are still appended after `[Stage, Error]` with no dedup. To re-raise with extra fields: `WorkflowAbort(a.reason, a.stage, a.message, a.next_step, fields=...)`.
- **Banner** — shows Category, Stage and Error from the abort's own reason, stage and message, and `Next step:` only when `abort.next_step` is set. `fields` never reach the banner, so the banner and the comment can differ. A next step meant for the comment only goes in `fields`.

## Script return value

- An `int` that is not a `bool` is the exit code: `run_workflow` returns it, with no success label and no end line. An `IntEnum` counts as an `int`.
- Any other value (`None`, a `bool`, a result object) is success: the success label (when a rule is set and labels are updated), then the end line, then exit code 0. When the label fails, `run_workflow` returns its rc and logs no end line. The value is passed to `end_line`.
- Pitfall: a script must not return a count as a bare `int`; it wraps it in a result object.

## `WorkflowAbort` rules

- Derives from `BaseException`, so the many `except Exception` handlers between a step and the runtime let it pass instead of swallowing it.
- A plain subclass, not a frozen dataclass: `contextlib` sets `__traceback__` on it while it propagates.
- Never raised in async / langchain code or worker threads — it must travel up the main thread's call stack to `run_workflow`.
- Never escapes `run_workflow`.
- `pytest.raises(Exception)` does not catch it; use `pytest.raises(WorkflowAbort)`. Never `except Exception` for it.
- Steps called outside `run_workflow` (entry-point steps, the rebase engine, `check_branch_status`, unconverted workflows) never raise it; they return outcomes.
- `run_guarded(on_abort=…)` reports it through the hook and returns 1; without a hook it is a crash.
- `WorkflowAbort.from_llm_error(exc, stage, message=None)` classifies an LLM exception via `llm_failure_reason` and fills `{reason}` in the stage template.

## Rule of two

A step moves to `workflow_steps` only when two workflows need identical behaviour; stage text and reason may be parameters. Example: `workflow_steps.commit.require_formatter_config(run, *, reason, stage)`: `create_plan`, `implement` and `fix_ci` use it.

Look-alikes that stay workflow-specific: the clean-tree check, commit and push, the "Uncommitted Changes" comment section.

## How to write a workflow

1. **Definition** (`definition.py`) — a `WorkflowDefinition` with labels, step texts, comment parts, end line.
2. **Step wrappers** (`steps.py`) — one per script line; each calls a helper and returns or raises `WorkflowAbort`. Document the raise in a `Raises:` section.
3. **Script** (`core.py`) — a function `(run: RunContext) -> object` calling the steps in order.
4. **Entry point** (`core.py`) — builds the `RunContext` and returns `run_workflow(run, script)`.
5. **Import contract** — add the script module to `workflow_scripts` in `.importlinter`.
6. **Tests** — steps tested with their helpers patched where `steps.py` imports them (`tests/workflows/create_plan/test_steps.py`); runtime behaviour is already covered in `tests/workflow_utils/test_runtime.py`.
