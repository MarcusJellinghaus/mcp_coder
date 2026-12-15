# Summary — #1888 refactor(review): review as a layered workflow script

Paths are relative to `src/mcp_coder/` unless they start with `tests/`, `docs/` or `.`.

## Goal

Convert the review workflow (lanes `review-plan` and `review-implementation`) to the layers, contracts and runtime of #1886 (`docs/architecture/workflows.md`):

- `workflows/review/core.py` holds only the script (business rules) and the entry point.
- Steps return results or raise `WorkflowAbort`.
- `run_workflow` reports failures and crashes.
- Review's own failure helper `handoff._fail` is removed.

Behaviour stays identical except for the listed deviations. Both C901 baseline entries (`run_review_workflow` 30, nested `body` 29) go away.

## Architectural / design changes

### Layers after the change

| Layer | Module | Contains |
|---|---|---|
| Script + entry point | `workflows/review/core.py` | `RoundState`, `review(run, *, state)` plus 3 private round functions; `run_review_workflow(...)` builds the `RunContext` and calls `run_workflow` |
| Definition | `workflows/review/definition.py` (new) | `ReviewDefinition(WorkflowDefinition)` with a `config: ReviewConfig` field, `review_definition(config)`, typed accessor `review_config(run)` |
| Step wrappers | `workflows/review/steps.py` (new content) | One function per script line; takes `run`; returns a result, raises `WorkflowAbort`, or (terminal outcome steps only) returns an rc. Also the loop constants |
| Technical helpers | `after_steps.py` (renamed from today's `steps.py`), `handoff.py`, `reviewer.py`, `gates.py`, `severity.py`, `review_log.py`, `verdict.py` | The actual work; never receive the run context |
| Runtime | `workflow_utils/runtime.py` (unchanged code) | Failed comment + label on `WorkflowAbort`, crash net, int return rule |

### Key design decisions (KISS)

- **Rename, then reuse the name.** Today's `review/steps.py` holds technical helpers (`_resolve_context`, `_after_steps`, `round_applied`). It moves unchanged to `after_steps.py`, and `steps.py` is reused for step wrappers.
- **Definition built from the config.** `review_definition(config)` copies `display_name`, `busy_label_id` and `failure_labels` from the `ReviewConfig`. It sets `success_label_id=None` (the script sets the final label), `end_line=None`, `crashed_parts=None` and `step_texts={}`. `ReviewConfig`, `cli/commands/review.py` and `test_config.py` stay unchanged.
- **One abort builder.** `handoff.review_abort(config, reason, *, round_number, verdict, details, exc) -> WorkflowAbort` replaces `_fail`:
  - Banner message: `"<name> review failed: <reason>[: <summary>]"`, with stage `"Review"`.
  - Comment Category, Stage, Error, Verdict and Next step all go through `WorkflowAbort.fields`, so the banner and the comment both look as they do today.
  - It logs the exception traceback once, on the `handoff` logger.
- **One state object.** `RoundState` is a small mutable dataclass in `core.py`: `run_number`, `base_branch`, `supervisor_sid`, `pending_ci_note`, `pending_noop_note`, `last_verdict`, `pending_log`.
  - `steps.py` imports it for type checking only (`if TYPE_CHECKING: from .core import RoundState`), so `core` → `steps` stays the only runtime import.
  - The entry point creates it and passes it into the script with `functools.partial(review, state=state)`.
  - Only the script assigns its fields; steps only read it.
  - `RunContext` stays frozen and generic.
- **Steps log the round lines directly.** "reviewer starting", "supervisor triage", "applying fixes" and the verdict line keep today's `logger.log(OUTPUT, ...)` text. No `step_texts` templates.
- **`abort_round`** is one named step for the 6 "write the round log, flush the whole tree, raise" sites. It keeps the flush inside the `review_round` phase.
- **Terminal outcome steps** return an rc and may touch labels and comments:
  - `finish_dismissed`: dismiss log, flush, success label, end line.
  - `hand_off`: wraps `handoff._route_to_human`.
- **`fail_open_ci_finding`** handles the rounds cap with an open CI note: scoped flush with push, then the `ci` abort.
- **Lane flags are visible `if`s in the script:** gate 1, the pre-CI format commit, gate 2, the PR-feedback fetch.
- **Category table stays review-owned** (`handoff._FAIL_REASONS`). No shared table.
- **Review keeps its own formatter-config step.** The shared `workflow_steps.commit.require_formatter_config` would break the Jenkins pattern `MC-REVIEW-GENERAL-UNLOGGED` and drop Category and the lane Stage.
- **Step tests where the step only aborts.** The existing tests drive every path through `run_review_workflow` with the helpers patched. New tests cover the new units: the definition, `review_abort`, and, in a new `tests/workflows/review/test_steps.py` (per `docs/architecture/workflows.md`, "How to write a workflow", item 6), the step wrappers that only abort: `require_formatter_config`, `require_no_open_tasks`, `abort_round` and `fail_open_ci_finding`. Their helpers are patched where `steps.py` imports them.

### The script (target shape)

```python
def review(run, *, state) -> int:
    config = review_config(run)
    require_formatter_config(run)
    if config.enforce_implementation_gates:
        require_no_open_tasks(run)
    for round_number in range(1, REVIEW_MAX_ROUNDS + 1):
        with log_phase("review_round", step=round_number) as phase:
            rc = _review_round(run, state, round_number, phase)
        if rc is not None:
            return rc
    if state.pending_ci_note:
        fail_open_ci_finding(run, state)
    return hand_off(run, state, REVIEW_MAX_ROUNDS, <pending log path>,
                    category="Round limit reached",
                    reason=f"{REVIEW_MAX_ROUNDS} rounds without converging")
```

`_review_round`, `_on_dismiss` and `_on_tasks` hold the round, dismiss and tasks rules (see step 5). Each function stays at C901 ≤ 15.

### Behaviour deviations (list them in the PR)

1. **Phase nesting.** An abort inside `review_round` ends that phase with `error`. The runtime's `failure_comment` phase is then logged after the round's end line, not inside it, which changes nesting and self-time in `phase_timeline`. `round_log_flush` stays inside the round.
2. **`issue_number=` keyword.** `handle_workflow_failure` now receives `issue_number=` (the value from `_resolve_context`; `None` falls back to the branch, as before).

## Files

### Created

- `src/mcp_coder/workflows/review/definition.py`
- `src/mcp_coder/workflows/review/steps.py` (new step-wrapper module, after the rename)
- `tests/workflows/review/test_definition.py`
- `tests/workflows/review/test_review_abort.py`
- `tests/workflows/review/test_steps.py` (new step-wrapper tests, step 5)

### Renamed

- `src/mcp_coder/workflows/review/steps.py` → `src/mcp_coder/workflows/review/after_steps.py`
- `tests/workflows/review/test_steps.py` → `tests/workflows/review/test_after_steps.py`

### Modified

- `src/mcp_coder/workflows/review/core.py`: script + entry point
- `src/mcp_coder/workflows/review/handoff.py`: adds `review_abort`, removes `_fail`
- `src/mcp_coder/workflow_utils/runtime.py`: module docstring only
- `.importlinter`: `mcp_coder.workflows.review.core` joins `workflow_scripts`
- `docs/architecture/workflows.md`
- `tests/workflows/review/`:
  - `conftest.py`
  - `test_core.py`, `test_core_failures.py`, `test_core_failure_detail.py`, `test_core_formatter_preflight.py`, `test_core_flush_ci.py`
  - `test_output_lines.py`, `test_phase_lines.py`, `test_gates.py`
  - `test_round_applied.py`, `test_after_steps_llm_rebase.py`
  - others only where a patch target moved

### Deleted

- `tests/workflows/review/test_handoff_fail.py` (its cases move to `test_review_abort.py` in step 3)

### Unchanged on purpose

- `workflows/review/config.py`, `cli/commands/review.py`, `tests/workflows/review/test_config.py`.
- `docs/repository-setup/github.md`: the hand-off comment stays in `review/handoff.py`.

## Steps

1. Rename `review/steps.py` → `after_steps.py` (pure move).
2. `definition.py`: `ReviewDefinition`, `review_definition`, `review_config`.
3. `handoff.review_abort`, with its tests.
4. Runtime wiring: the existing `body` runs under `run_workflow` with `review_definition`; `raise review_abort(...)` replaces every `return _fail(...)`; the failure patch point moves to `failure_handling`; remove `_fail` and `test_handoff_fail.py`. The `noqa: C901` comments stay.
5. Layered script: new `steps.py` with `test_steps.py`, `RoundState` and the split script in `core.py`, `core.*` patch targets move to `steps.*`, add the import contract, remove both `noqa: C901`.
6. Docs: `workflows.md` and the `runtime.py` docstring.
