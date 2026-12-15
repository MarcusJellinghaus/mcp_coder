# Step 2 — Int return rule in `runtime._finish`

Read [summary.md](./summary.md) first. Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## LLM prompt

> Implement step 2 of `pr_info/steps/summary.md`, following `pr_info/steps/step_2.md`. Work test-first: write the tests in WHERE/Tests, see them fail, then implement. Keep `create_plan` and every existing test unchanged. Make the project's checks pass and produce exactly one commit.

## WHERE

- `workflow_utils/runtime.py`: `_finish`, the `run_workflow` docstring, and the module docstring (the "Workflow scripts and their steps own none of this" paragraph). Add one sentence there: a script that returns an `int` exits with that code and skips the success label and the end line.
- `docs/architecture/workflows.md`: `## Script return value` and the Runtime contract bullet.
- Tests: `tests/workflow_utils/test_runtime.py`, a new class `TestIntReturn`.

## WHAT

`_finish(run: RunContext, result: object) -> int` keeps its signature.

## ALGORITHM

```python
def _finish(run, result):
    if isinstance(result, int) and not isinstance(result, bool):
        return result                      # script's exit code: no label, no end line
    rc = _apply_success_label(run)         # unchanged from here
    ...
```

- `_finish` docstring: "Success path, unless the script returned an exit code." Returns: the script's `int` as given; otherwise `0`, or the label rc (with no end line) when the label failed.
- `run_workflow` docstring:
  - replace "Any return value of `script` counts as success" with the rule: an `int` that is not a `bool` is the exit code, with no success label and no end line; any other value is success (success label when a rule is set and labels are updated, then the end line);
  - Returns: "the script's `int` return value; else `0` on success, the label exit code when the success label could not be applied, `1` on an abort or a netted exception."

## DATA

- An `int` result (including an `IntEnum`), except a `bool`, is returned as is.
- Any other result (`None`, `True` / `False`, a result object) goes through today's success path, and is passed to `end_line`.

## Docs (`docs/architecture/workflows.md`)

Rewrite `## Script return value`. Drop "(agreed, not yet implemented)" and the sentence "Any non-`int` return is success". Replace it with:
- An `int` that is not a `bool` is the exit code: `run_workflow` returns it, with no success label and no end line. An `IntEnum` counts as an `int`.
- Any other value (`None`, a `bool`, a result object) is success: the success label (when a rule is set and labels are updated), then the end line, then exit code 0. When the label fails, `run_workflow` returns its rc and logs no end line. The value is passed to `end_line`.
- Pitfall: a script must not return a count as a bare `int`; it wraps it in a result object.

In the **Runtime** contract bullet, add: "an `int` return is the exit code (see [Script return value](#script-return-value))."

## Tests (write first)

`tests/workflow_utils/test_runtime.py`, new class `TestIntReturn`. It uses the `mock_label`, `mock_handle` and `caplog` fixtures and `caplog.at_level(OUTPUT, logger=RUNTIME)`.

- `test_int_is_exit_code`, parametrized with `[0, 1, 3]`:
  - `rc = run_workflow(_run(), lambda _r: value)`;
  - assert `rc == value`, `mock_label.assert_not_called()`, `not _output_messages(caplog)` and `mock_handle.assert_not_called()`.
- `test_non_int_is_success` (regression guard: every case already takes the success path today, so it passes before the change too and "see them fail" does not apply to it), parametrized with `[True, False, object()]` and ids `["true", "false", "result_object"]`:
  - assert `rc == 0` and `mock_label.assert_called_once()`;
  - assert that `_output_messages(caplog)` has exactly one entry, which starts with `"END result="`.
