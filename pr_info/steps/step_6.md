# Step 6: Architecture docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`. Update `docs/architecture/workflows.md` and the module docstring of `src/mcp_coder/workflow_utils/runtime.py` to match the converted review workflow. Documentation only; no code behaviour changes. Produce one commit.

## WHERE

- `docs/architecture/workflows.md`
- `src/mcp_coder/workflow_utils/runtime.py` (module docstring only)

## WHAT

In `docs/architecture/workflows.md`:

1. **Contracts → Step.** After "Never returns an exit code, never touches labels or comments", add the exception: *terminal outcome steps* (review's `finish_dismissed`, `hand_off`) return the run's exit code and may set the final label or post a hand-off comment; the script returns that rc (see [Script return value](#script-return-value)).
2. **Contracts → new bullet "Terminal outcome steps".** Move the #1888 entry here from "Later extensions". Describe it in one or two lines: a terminal step ends the run with an rc; the runtime adds no success label and no end line.
3. **Contracts → Script.** Add one line: a script may open a phase (`log_phase`) around a loop body. An abort escaping that phase ends it with `error`, and the runtime's `failure_comment` phase follows the loop phase's end line.
4. **Known gaps.** Remove the `review` line, and remove `review` from "Final label set in the script".
5. **Later extensions.** Remove "Terminal outcome steps (#1888)" (keep "notice steps (#1889)").
6. **Layers or Purpose.** Where the text says only `create_plan` is converted, mention `review` as the second converted workflow; one sentence is enough.

In `runtime.py`'s module docstring: after "it never returns an exit code and never touches labels or comments", add "(except terminal outcome steps, which return the exit code the script returns)".

## HOW

- Keep the existing style: short bullets, no restating of code.
- `docs/repository-setup/github.md` keeps citing `review/handoff.py` for comments; the hand-off comment is still posted there. No change.

## ALGORITHM

None.

## DATA

None.

## Tests

None (documentation). The project's checks must still pass.
