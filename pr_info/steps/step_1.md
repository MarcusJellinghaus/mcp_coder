# Step 1 — Tool-neutral prompt wording + tests

See [summary.md](./summary.md).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_1.md`. Implement step 1 only, test first:
> 1. Add the two tests below to `tests/prompts/test_workflow_prompt_text.py` and confirm they fail.
> 2. Edit `src/mcp_coder/prompts/prompts.md` as below so they pass.
>
> Run the quality checks the project's rules require, fix all issues, and prepare the commit message. Do not touch any other file.

## WHERE

- `tests/prompts/test_workflow_prompt_text.py`
- `src/mcp_coder/prompts/prompts.md`, sections:
  - `#### Task Tracker Update Prompt`
  - `### Implementation Plan Creation`
  - `#### CI Fix Prompt`

## WHAT

### Tests (add next to the existing module constants and tests)

```python
_NO_CHECK_TOOL_LIST_RULE = (
    "Don't list individual check tools in plan steps or tracker sub-tasks "
    "unless the issue itself requires a specific check; the project's rules "
    "decide which checks run when."
)

_CI_FIX_CHECK_SCOPE = (
    "all checks the project's rules ask for per change, "
    "not just the one that failed"
)


@pytest.mark.parametrize(
    "prompt_name",
    ["Implementation Plan Creation", "Task Tracker Update Prompt"],
)
def test_plan_prompt_forbids_check_tool_lists(prompt_name: str) -> None:
    """Plan and tracker prompts leave the choice of checks to the project's rules."""
    assert _NO_CHECK_TOOL_LIST_RULE in _load(prompt_name)


def test_ci_fix_prompt_scopes_checks_to_project_rules() -> None:
    """The CI fix runs the per-change checks the project's rules ask for."""
    assert _CI_FIX_CHECK_SCOPE in _load("CI Fix Prompt")
```

Leave the existing tests unchanged.

### Prompt text (`prompts.md`)

1. **Task Tracker Update Prompt:** insert a blank line and then the `_NO_CHECK_TOOL_LIST_RULE` sentence, on one line, directly after the standard sub-task list (after `- Commit message prepared`). Keep `- Quality checks — fix all issues` exactly as it is.
2. **Implementation Plan Creation:** add a bullet to `### Requirements:` after the "Keep code changes minimal" bullet: `- ` + the `_NO_CHECK_TOOL_LIST_RULE` sentence, on one line.
3. **CI Fix Prompt**, step 3:
   - Before: `3. Run the project's quality checks — all of them, not just the one that failed`
   - After: `3. Run the project's quality checks — all checks the project's rules ask for per change, not just the one that failed`

## HOW

- The tests use the existing `_load()` helper (`get_prompt` on `PROMPTS_FILE_PATH`). No new imports.
- Each sentence must sit on a single line in `prompts.md` so the substring assertion matches.
- The new text must not contain "pylint", "pytest", "mypy" or "python project" in any letter case: `test_slotted_prompt_is_language_neutral` and `test_task_tracker_update_is_language_neutral` must keep passing.

## ALGORITHM

None (text edits plus substring assertions).

## DATA

Two `str` module constants in the test file. No production code changes.
