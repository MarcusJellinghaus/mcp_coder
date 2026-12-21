# Step 1 — Plans name TESTS; plan review checks them

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement Step 1 only: add the TESTS item to the plan prompt and to the `implementation_new_tasks` skill, and add the TESTS check to the headless plan-reviewer prompt and to the `plan_review` skill. Write the tests first. Use the exact wording below, and keep each pinned sentence on one line of its own so the substring test matches.

## WHERE

- `tests/prompts/test_workflow_prompt_text.py`
- `src/mcp_coder/prompts/prompts.md`: sections "Implementation Plan Creation" and "Review Plan Reviewer"
- `.claude/skills/implementation_new_tasks/SKILL.md`: "Each Step Must Specify"
- `.claude/skills/plan_review/SKILL.md`: "Focus on"

## WHAT

### Tests (write first)

In `tests/prompts/test_workflow_prompt_text.py`, add the constants after `_CI_FIX_RERUN_SCOPE`:

```python
_PLAN_STEP_TESTS = (
    "**TESTS**: the test files to write or change; the slow or integration tests "
    "that exercise this step, as test files or as test groups named in the "
    'project\'s rules ("none" if none); tests that need external services only '
    "when the step is about that service"
)

_PLAN_REVIEW_TESTS_CHECK = (
    "Each step needs a TESTS item that matches the step; "
    "a missing or mismatched TESTS item is a `high` finding."
)

_TESTS_ITEM_PINS = [
    ("Implementation Plan Creation", _PLAN_STEP_TESTS),
    ("Review Plan Reviewer", _PLAN_REVIEW_TESTS_CHECK),
]
```

Add one parametrized test:

```python
@pytest.mark.parametrize(("prompt_name", "text"), _TESTS_ITEM_PINS)
def test_prompt_carries_step_tests_wording(prompt_name: str, text: str) -> None:
    """Plan, plan-review and implement prompts agree on each step's TESTS item."""
    assert text in _load(prompt_name)
```

### Prompt and skill text

1. `prompts.md` › Implementation Plan Creation › "Each Step Must Specify": append after the `**DATA**` line:
   ```
   - **TESTS**: the test files to write or change; the slow or integration tests that exercise this step, as test files or as test groups named in the project's rules ("none" if none); tests that need external services only when the step is about that service
   ```
2. `.claude/skills/implementation_new_tasks/SKILL.md` › "Each Step Must Specify": append the same line after `**DATA**`.
3. `prompts.md` › Review Plan Reviewer: add a line of its own directly after the **Scope** paragraph's last line ("…untestable steps, scope creep). Skip cosmetic nitpicks and speculative rewrites."), inside the same paragraph:
   ```
   Each step needs a TESTS item that matches the step; a missing or mismatched TESTS item is a `high` finding.
   ```
4. `.claude/skills/plan_review/SKILL.md` › "Focus on": insert directly after `- Test coverage strategy`:
   ```
   - TESTS in every step — present and matching the step (external-service tests only when the step is about that service)
   ```

## HOW

- `_load()` (existing) reads the sections via `get_prompt`. No new imports.
- "Implementation Plan Creation" is in `_SLOTTED_PROMPTS`, so `test_slotted_prompt_is_language_neutral` must still pass. The wording has no "pytest"/"mypy"/"pylint"/"python project".
- Both skills are deployed by `mcp-coder init`, so `tests/cli/commands/test_init_deployed_neutral.py` must still pass. The wording has no "python", ".py" or tool names.
- The plan-reviewer placeholders are filled with `str.replace`, so the new line must not contain `{…}`. It doesn't.
- No line in the "Review Plan Reviewer" body may start with `#`.

## ALGORITHM

None. This is text only.

## DATA

`_TESTS_ITEM_PINS: list[tuple[str, str]]` is a list of (prompt section name, pinned text) pairs. Step 2 appends the implement-prompt entry.

## TESTS

- Write or change: `tests/prompts/test_workflow_prompt_text.py`
- Unit tests that must still pass: `tests/prompts/test_workflow_prompt_text.py`, `tests/prompts/test_prompt_loader.py`, `tests/cli/commands/test_init_deployed_neutral.py`
- Slow or integration tests: none
