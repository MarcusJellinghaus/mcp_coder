# Step 2 — Rule sentence in the plan-creation and plan-review prompts

Read `pr_info/steps/summary.md` first. Step 1 added the section "What a step may do" to `.claude/knowledge_base/planning_principles.md`; the prompts point to it.

## LLM prompt

> Implement step 2 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_2.md`.
> First add the test constant and the parametrized test to
> `tests/prompts/test_workflow_prompt_text.py` and confirm it fails. Then add the rule sentence to
> "Implementation Plan Creation" and "Review Plan Reviewer" in `src/mcp_coder/prompts/prompts.md`,
> the `high` sentence to "Review Plan Reviewer", and the one-line reminder to "Initial Analysis".
> Keep the rule sentence on a single line in both prompts. Run the project's configured checks and
> the TESTS below, and fix what they report.

## WHERE

- `tests/prompts/test_workflow_prompt_text.py`
- `src/mcp_coder/prompts/prompts.md` (sections "Initial Analysis", "Implementation Plan Creation", "Review Plan Reviewer")

## WHAT

### Test (write first)

In `tests/prompts/test_workflow_prompt_text.py`, add a constant next to `_NO_CHECK_TOOL_LIST_RULE`:

```python
_STEP_SCOPE_RULE = (
    "A step must not ask for commits, pushes, branches, PRs or CI results, "
    "dependency or lockfile changes, shell commands, GitHub writes, "
    "edits to protected files, work that needs a person, or build or install state; "
    'see "What a step may do" in `.claude/knowledge_base/planning_principles.md`, '
    "if present."
)
```

Add a test after `test_plan_prompt_forbids_check_tool_lists`:

```python
@pytest.mark.parametrize(
    "prompt_name", ["Implementation Plan Creation", "Review Plan Reviewer"]
)
def test_plan_prompts_limit_steps_to_implement_run(prompt_name: str) -> None:
    """Plan creation and plan review share the rule on what a step may ask for."""
    assert _STEP_SCOPE_RULE in _load(prompt_name)
```

### Prompt text

1. **"Initial Analysis"**: add one line after `What are the implementation steps?`:

   ```
   Plan only steps the automated implement run can do: no commits, pushes, CI checks, shell commands, dependency changes or GitHub writes.
   ```

2. **"Implementation Plan Creation"** → "Requirements": add a bullet right after the "Don't list individual check tools …" bullet:

   ```
   - A step must not ask for commits, pushes, branches, PRs or CI results, dependency or lockfile changes, shell commands, GitHub writes, edits to protected files, work that needs a person, or build or install state; see "What a step may do" in `.claude/knowledge_base/planning_principles.md`, if present.
   ```

3. **"Review Plan Reviewer"** → "Scope" paragraph: add two lines right after the line `Each step needs a TESTS item that matches the step; …`:

   ```
   A step must not ask for commits, pushes, branches, PRs or CI results, dependency or lockfile changes, shell commands, GitHub writes, edits to protected files, work that needs a person, or build or install state; see "What a step may do" in `.claude/knowledge_base/planning_principles.md`, if present.
   A step that breaks this rule is a `high` finding: it blocks the implement run.
   ```

Wording limits: no `[check_instructions]` placeholder, no Python tool names, no "stop and report", no `{`/`}` (the reviewer prompt is filled with `{issue_number}`-style placeholders). The file grows by four lines (706 → 710, limit 750).

## HOW

`_load(prompt_name)` reads the section through `get_prompt(str(PROMPTS_FILE_PATH), name)`, as the existing tests in the file do. No other imports.

## ALGORITHM

None.

## DATA

`_STEP_SCOPE_RULE: str`, the exact rule sentence shared by both prompts.

## TESTS

- Change: `tests/prompts/test_workflow_prompt_text.py` (new constant and parametrized test).
- Also run: `tests/workflows/implement/test_task_processing_blocked.py` (the plan-creation prompt still offers the `.blocked.txt` exit and doesn't say "stop and report").
- Slow or integration tests: none.
