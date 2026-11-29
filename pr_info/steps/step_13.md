# Step 13: `create-plan` — labelled step lines and end line

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_13.md`.
Tests first (`tests/workflows/create_plan/test_output_lines.py`), then
`workflows/create_plan/core.py`. The file is at 735 lines (limit 750). Run the
checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflows/create_plan/core.py`
- New test: `tests/workflows/create_plan/test_output_lines.py`

## WHAT

```python
PLAN_CREATION_LABEL = "Plan creation"
```

## HOW

- The seven `logger.info("Step n/7: …")` lines (1–3 and 7 in
  `run_create_plan_workflow`, 4–6 in `run_planning_prompts`) become
  `logger.log(OUTPUT, "%s step n/7: …", PLAN_CREATION_LABEL, …)` with the same
  text after the label.
- Commit message: `f"{PLAN_CREATION_LABEL}: add plan for issue #{issue_number}"`.
- End line: `Create plan workflow completed successfully!` →
  `logger.log(OUTPUT, "Create plan workflow completed successfully in %s!",
  format_elapsed_time(time.time() - start_time))` (still only after a successful
  label update; `update_success_label` already returns early on failure).
- If `check_file_size` reports `create_plan/core.py` over 750 lines, move
  `validate_output_files` into `create_plan/prerequisites.py` with
  `mcp__mcp-tools-py__move_symbol` and update its importers and patch strings.

## ALGORITHM

None.

## DATA

Unchanged.

## Tests (`tests/workflows/create_plan/test_output_lines.py`)

Reuse the mocks of the existing create-plan core tests.

- **Exact OUTPUT set** (`test_create_plan_output_line_set`): successful run
  with `update_issue_labels=True` (`IssueManager` mocked, `apply_final_label`
  real) and `time.time` patched so the elapsed text is fixed. With
  `caplog.set_level(OUTPUT)`, the list of `r.getMessage()` for
  `r.levelno == OUTPUT`, in order, **equals** (not includes) exactly:
  `Plan creation step 1/7: Validating prerequisites...`,
  `Plan creation step 2/7: Managing branch...`,
  `Plan creation step 3/7: Setting up pr_info/ directory structure...`,
  `Plan creation step 4/7: Running initial analysis for issue #<n> '<title>'...`,
  `Plan creation step 5/7: Running simplification review...`,
  `Plan creation step 6/7: Generating implementation plan...`,
  `Plan creation step 7/7: Validating output files...`,
  `Successfully updated issue #<n> label: <planning> → <plan review>` (from
  step 3), `Create plan workflow completed successfully in <elapsed>!`. Equality
  checks the no-duplicates rule (no `✓ Issue label updated` line).
- In that exact-set test, the lines matching `SECTION_PATTERN` are exactly the
  seven step lines; the label line and the end line do not match.
- Label update failing → no end line.

Update existing tests asserting `Step n/7:` messages.
