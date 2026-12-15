# Summary — #1901 runtime extensions: `WorkflowAbort.fields` merge rule and int return rule

Parent epic: #1884. Builds on #1886 (PR #1900). Unblocks #1887, #1888, #1889.

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Goal

Add the two runtime extensions that #1886 deferred, so the three workflow conversions can use them without each editing the runtime:

1. **`WorkflowAbort.fields`**: a step can add, override or remove "Failed" comment fields.
2. **Int return rule**: a script that returns a plain `int` sets the exit code itself.

## Architectural / design changes

### 1. Comment fields on an abort (step 1)

- `WorkflowAbort.__init__(reason, stage, message, next_step=None, *, fields=())`.
  - `fields` is keyword-only, typed `tuple[CommentField, ...]` and stored as given.
  - `WorkflowAbort` stays a plain `BaseException` subclass, not a dataclass.
  - `from_llm_error` passes no fields.
- `runtime._report_abort` merges three layers **by label**. Later layers win:
  1. base: `Stage` = `abort.stage`, `Error` = `abort.message`, `Next step` = `abort.next_step`;
  2. the definition's `failed_parts(run, reason)` fields;
  3. `abort.fields`.
- The merge is an inline `dict`, built from the base and then updated with each layer. The merged field list goes to `build_failure_comment`, which already:
  - skips `None` values, so `None` removes a label;
  - sorts by `FIELD_ORDER`;
  - adds `Branch`, `Elapsed` and `Build` itself. Fields cannot override or remove these three. This is documented, not enforced.
- The banner (`WorkflowFailure`) still comes from the abort's own `stage` / `message` / `next_step`, so the banner and the comment can differ.
- **Banner Next step rule:** a `Next step:` line appears in the banner only when `abort.next_step` is set. To show a next step in the comment only, pass it through `fields`.
- With no abort fields and `failed_parts` returning `[]`, the field list is exactly today's: `[Stage, Error, Next step]`.

### 2. Int return rule (step 2)

- `runtime._finish` begins with `isinstance(result, int) and not isinstance(result, bool)`. If that holds, it returns `result` as the exit code: no success label, no end line.
  - An `IntEnum` also counts as an int.
- Any other value (`None`, a `bool`, a result object) takes today's success path.
- Pitfall: a script must not return a count as a bare `int`; it wraps the count in a result object.

### Not changed

- `create_plan` returns `None` and raises aborts without fields. Its behaviour and tests stay the same.
- `_report_abort` still calls `handle_workflow_failure` positionally.
- No new modules, no new public functions, no new helpers.

## Files modified

| File | Change |
|---|---|
| `workflow_utils/failure_handling.py` | `fields` keyword on `WorkflowAbort`. Fix three stale docstrings: the module docstring, `GuardOutcome`, and `run_guarded`'s `build_comment` arg (step 1) |
| `workflow_utils/runtime.py` | Inline three-layer merge in `_report_abort` (step 1). Int rule in `_finish` and the `run_workflow` docstring (step 2) |
| `docs/architecture/workflows.md` | Step 1: the `fields` contract, merge order, owned `Branch`/`Elapsed`/`Build`, the banner Next step rule, and the `fields` bullet removed from "Later extensions". Step 2: `## Script return value` rewritten as contract |
| `tests/workflow_utils/test_workflow_abort.py` | `fields` default and storage (step 1) |
| `tests/workflow_utils/test_runtime.py` | Merge-layer tests and today's field list (step 1). Int-rule tests (step 2) |

No files are created or deleted outside `pr_info/`.

## Steps

1. [step_1.md](./step_1.md): `WorkflowAbort.fields`, the merge in `_report_abort`, docstring fixes, docs, tests.
2. [step_2.md](./step_2.md): the int return rule in `_finish`, the `run_workflow` docstring, docs, tests.
