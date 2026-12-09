# Step 1 — Move the full-suite-once rule from CLAUDE.md into the implementation prompt

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement Step 1 of `pr_info/steps/step_1.md` (context: `pr_info/steps/summary.md`).
> Test first: add the constant and the test to `tests/prompts/test_workflow_prompt_text.py` and
> see it fail. Then add the bullet to `src/mcp_coder/prompts/prompts.md`, trim the Pytest
> paragraph of `.claude/CLAUDE.md`, and reword the bullet in
> `docs/processes-prompts/processes/05-implementation.md`, all using the exact text below.
> Change nothing else. Run the quality checks, format, and write the commit message.

## WHERE

| File | Location |
|------|----------|
| `tests/prompts/test_workflow_prompt_text.py` | constant after `_CI_FIX_CHECK_SCOPE`; test at end of file |
| `src/mcp_coder/prompts/prompts.md` | "Implementation Prompt Template using task tracker", **2. FOR EACH SUB-TASK** |
| `.claude/CLAUDE.md` | "Code quality checks" → **Pytest:** paragraph |
| `docs/processes-prompts/processes/05-implementation.md` | bullet list under the implement workflow description |

## WHAT

### 1. Test (write first, must fail)

```python
_IMPLEMENT_FULL_SUITE_ONCE = (
    'Run the full unit suite once per step, in its "Quality checks" sub-task. '
    "In the other sub-tasks, run only the changed modules' tests, "
    "where the project's checks can select them."
)


def test_implementation_prompt_runs_full_suite_once_per_step() -> None:
    """The implement step runs the full unit suite once, in its Quality checks sub-task."""
    assert _IMPLEMENT_FULL_SUITE_ONCE in _load(
        "Implementation Prompt Template using task tracker"
    )
```

### 2. Prompt bullet

In `src/mcp_coder/prompts/prompts.md`, insert directly after
`- Run the project's quality checks when required`:

```
- Run the full unit suite once per step, in its "Quality checks" sub-task. In the other sub-tasks, run only the changed modules' tests, where the project's checks can select them.
```

### 3. CLAUDE.md Pytest paragraph

Edit `.claude/CLAUDE.md` with `mcp__mcp-workspace__edit_file`:

- Remove ` — in an implement step, before completing the step, with its "Quality checks" sub-task`
  (the full stop after "before you finish" stays).
- Remove the sentence `Misses are caught later: in implement steps by the `implement_final` gate, elsewhere by CI.`
  and the space before it.

Resulting paragraph, exactly:

```
**Pytest:** while working, run only the tests of the modules you changed: relative test-file paths in `extra_args`, plus the unit filter (an absolute path is ignored and the whole suite runs; a path without the filter also runs that file's integration tests). Run the full unit suite once, before you finish. If that run fails, fix and re-run only the failed tests and the changed modules' tests, not the full suite again.
```

Leave everything else in the section untouched (Pylint line, Ruff line, integration-marker
paragraph, the unit-filter sentence with "as the `implement_final` gate's `test@quick` does",
recipes, markers).

If `mcp__mcp-workspace__edit_file` refuses to write `.claude/CLAUDE.md`, write one line to
`pr_info/.blocked.txt` saying so, and stop. Never fall back to a native or shell tool.

### 4. Process doc

In `docs/processes-prompts/processes/05-implementation.md`, replace

```
- The LLM runs the project's quality checks after each step, as its prompt tells it to
```

with

```
- The LLM runs the project's quality checks while working and the full unit suite once per step, in its "Quality checks" sub-task, as its prompt tells it to
```

## HOW

- No imports or new modules. The test reuses the existing `_load()` helper (`get_prompt` on the
  shipped `prompts.md`).
- Existing tests that must keep passing and constrain the bullet's wording:
  - `test_slotted_prompt_is_language_neutral`: the bullet names no "pytest", "pylint" or "mypy".
  - `test_complete_the_step_rule_is_conditioned`
    (`tests/workflows/implement/test_task_processing_blocked.py`): the bullet contains neither
    "before finishing" nor `[x]`.

## ALGORITHM

```
test: load "Implementation Prompt Template using task tracker" section from prompts.md
test: assert the exact bullet text is a substring of it
prompts.md: insert bullet after "Run the project's quality checks when required"
CLAUDE.md: delete implement-step clause + "Misses are caught later" sentence
05-implementation.md: replace one bullet
```

## DATA

- `_IMPLEMENT_FULL_SUITE_ONCE: str` — module-level constant, the bullet text without the leading `- `.
- The test returns `None`; no other data structures.

## Checks

- `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`.
- Targeted pytest with the unit filter on `tests/prompts/test_workflow_prompt_text.py` and
  `tests/workflows/implement/test_task_processing_blocked.py`.
- Full unit suite once.
- `mcp__mcp-tools-py__run_format_code`.

## Commit message

```
docs(prompts): move implement-step test rule into implementation prompt

CLAUDE.md is read by every session; the rule to run the full unit suite
in the "Quality checks" sub-task applies only to implement steps. Move it
into the shipped implementation prompt and keep the generic rule in
CLAUDE.md. Pin the new bullet in test_workflow_prompt_text.py and update
the implementation process doc.
```
