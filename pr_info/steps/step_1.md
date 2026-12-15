# Step 1 — `WorkflowAbort.fields` and the three-layer merge in `_report_abort`

Read [summary.md](./summary.md) first. Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## LLM prompt

> Implement step 1 of `pr_info/steps/summary.md`, following `pr_info/steps/step_1.md`. Work test-first: write the tests in WHERE/Tests, see them fail, then implement. Keep `create_plan` and every existing test unchanged. Make the project's checks pass and produce exactly one commit.

## WHERE

- `workflow_utils/failure_handling.py`: `WorkflowAbort.__init__`, the class docstring, the module docstring, the `GuardOutcome` docstring, and `run_guarded`'s `build_comment` arg doc.
- `workflow_utils/runtime.py`: `_report_abort`, and the `failed_parts` attribute in the `WorkflowDefinition` docstring. Update that attribute in one line: its fields can also override or remove the `Stage`, `Error` and `Next step` fields by label.
- `docs/architecture/workflows.md`: the Contracts section and "Later extensions".
- Tests:
  - `tests/workflow_utils/test_workflow_abort.py`: class `TestWorkflowAbortType`;
  - `tests/workflow_utils/test_runtime.py`: class `TestAbort`.

## WHAT

```python
class WorkflowAbort(BaseException):
    def __init__(
        self,
        reason: str,
        stage: str,
        message: str,
        next_step: str | None = None,
        *,
        fields: tuple[CommentField, ...] = (),
    ) -> None:
        ...
        self.fields = fields
```

- Add `fields` to the Attributes list in the class docstring: "Extra comment fields merged over the definition's `failed_parts` by label; a `None` value removes the label. Never shown in the banner."
- `from_llm_error` stays unchanged and passes no fields.
- `CommentField` is defined above `WorkflowAbort` in the same module, so no import change is needed.

`runtime._report_abort(run, abort) -> None` keeps its signature. Only the `fields=` argument of `build_failure_comment` changes.

## ALGORITHM (`_report_abort`, inline, no helper)

```python
parts, extra = definition.failed_parts(run, abort.reason) if definition.failed_parts else ([], None)
merged: dict[str, str | None] = {
    "Stage": abort.stage, "Error": abort.message, "Next step": abort.next_step}
merged.update(parts)          # layer 2: definition
merged.update(abort.fields)   # layer 3: abort wins
comment = build_failure_comment(..., fields=list(merged.items()), ...)
```

- `WorkflowFailure(...)` and the positional `handle_workflow_failure(failure, comment, run.project_dir, ...)` call stay as they are.
- Update the `_report_abort` docstring in two or three lines:
  - comment fields = base, then `failed_parts`, then `abort.fields`, merged by label, with `None` removing a label;
  - the banner uses the abort's own stage, message and `next_step`.

## DATA

- `merged` holds label → value. Insertion order is kept: base labels first, then new labels from the later layers. `build_failure_comment` sorts by `FIELD_ORDER` and drops `None` values.
- With no abort fields and `failed_parts` returning `[]`, the field list is exactly `[("Stage", abort.stage), ("Error", abort.message), ("Next step", abort.next_step)]`, the same as today.

## Stale docstrings (`failure_handling.py`)

- **Module docstring:** replace "used by both the implement and create-pr workflows" with what the module holds: `WorkflowAbort`, building and parsing the failure comment, the failure banner, the label transition and comment posting, and the `run_guarded` safety net. All workflows and the workflow runtime use it.
- **`GuardOutcome`:** replace "from its own live locals at net time" with: passed to the `build_comment` callback, which is called once at net time, so a workflow can add fields and a section to the "Crashed" comment (e.g. `implement`'s `Progress: X/Y` line, read from the task tracker).
- **`run_guarded`, `build_comment` arg:** "Optional callback returning `(extra_fields, extra_section)` for the net comment; called once at net time with the `GuardOutcome`." Drop "reflects live locals".

## Docs (`docs/architecture/workflows.md`)

- **Contracts → Step:** the signature becomes `WorkflowAbort(reason, stage, message, next_step=None, *, fields=())`.
- **Contracts, new bullet "Failed comment fields":**
  - three layers merged by label, later layers winning: (1) `Stage` / `Error` / `Next step` from the abort, (2) `failed_parts(run, reason)`, (3) `abort.fields`;
  - a `None` value removes the label, e.g. `("Stage", None), ("Error", None)`;
  - fields are sorted by `FIELD_ORDER`;
  - `Branch`, `Elapsed` and `Build` are added by `build_failure_comment`, and fields cannot override or remove them;
  - the label merge applies only to "Failed" comments: `crashed_parts` fields are still appended after `[Stage, Error]` with no dedup;
  - to re-raise with extra fields: `WorkflowAbort(a.reason, a.stage, a.message, a.next_step, fields=...)`.
- **Contracts, new bullet "Banner":**
  - the banner shows Category, Stage and Error from the abort's own reason, stage and message;
  - it shows `Next step:` only when `abort.next_step` is set;
  - `fields` never reach the banner, so the banner and the comment can differ;
  - a next step meant for the comment only goes in `fields`.
- **"Later extensions":** remove the `WorkflowAbort.fields` bullet. Leave "Known gaps" as is.

## Tests (write first)

`tests/workflow_utils/test_workflow_abort.py`, class `TestWorkflowAbortType`:
- `test_fields_default_to_empty`: `_abort().fields == ()`. Also `WorkflowAbort.from_llm_error(LLMTimeoutError("t"), "P ({reason})").fields == ()`.
- `test_fields_stored`: `WorkflowAbort("r", "s", "m", fields=(("Verdict", "x"),)).fields == (("Verdict", "x"),)`.

`tests/workflow_utils/test_runtime.py`, class `TestAbort` (use the existing `mock_handle` fixture):
- **`test_merge_layers`**: parametrized with ids. Each case gives `failed_parts` fields (definition `failed_parts=MagicMock(return_value=(parts, None))`), `abort.fields`, and `expected: dict[str, str | None]`. The abort is always `WorkflowAbort("prereq", "S", "m", fields=...)`.

  | id | parts | abort fields | expected |
  |---|---|---|---|
  | `failed_parts_beats_base` | `[("Stage", "P")]` | `()` | `{"Stage": "P", "Error": "m"}` |
  | `abort_fields_beat_both` | `[("Stage", "P")]` | `(("Stage", "A"),)` | `{"Stage": "A"}` |
  | `none_in_failed_parts_removes` | `[("Error", None)]` | `()` | `{"Error": None, "Stage": "S"}` |
  | `none_in_abort_fields_removes` | `[("Stage", "P")]` | `(("Stage", None),)` | `{"Stage": None}` |
  | `comment_only_next_step` | `[]` | `(("Next step", "X"),)` | `{"Next step": "X"}` |

  Assertions:
  - for each label: a `None` value means `f"**{label}:**"` is not in the comment; otherwise `comment.count(f"**{label}:**") == 1` and `f"**{label}:** {value}"` is in the comment;
  - in every case the banner is unchanged: `failure.stage == "S"`, `failure.message == "m"`, `failure.next_step is None`.
- **`test_no_fields_gives_todays_field_list`** (regression guard: it passes before the change too, so "see them fail" does not apply to it): patch `f"{FAILURE_HANDLING}.build_failure_comment"` with `wraps=failure_handling.build_failure_comment`, run with an abort that has no fields, then assert `spy.call_args.kwargs["fields"] == [("Stage", "S"), ("Error", "m"), ("Next step", None)]`.
