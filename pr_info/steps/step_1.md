# Step 1 — Review fixes and CI fixes run targeted tests

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the tests first, then the implementation. Keep changes minimal. One commit.

## WHERE

- `src/mcp_coder/workflows/review/reviewer.py` — `_run_reviewer` (fresh-review and
  task-application branches)
- `src/mcp_coder/prompts/prompts.md` — "Review Implementation Reviewer", "CI Fix Prompt"
- `tests/workflows/review/test_reviewer.py`
- `tests/prompts/test_workflow_prompt_text.py`
- `docs/configuration/toolkits.md` — notes under the step-to-request table

## WHAT

No new functions. `_run_reviewer(...)` keeps its signature. The fresh-review branch
(`tasks is None`) fills slots; the task-application branch gets one clause in its resume
prompt.

Import in `reviewer.py`:

```python
from mcp_coder.utils.prompt_slots import fill_prompt, resolve_prompt_slots
```

## ALGORITHM (`_run_reviewer`, fresh-review branch)

```
prompt = get_prompt(PROMPTS_FILE_PATH, config.reviewer_prompt_header)
prompt = prompt.replace("{issue_number}", ...) ... .replace("{strict_from_round}", ...)   # unchanged
prompt = fill_prompt(prompt, {}, resolve_prompt_slots(prompt, project_dir, provider, None))
if ci_note: prompt += "\n\n" + ci_note        # unchanged, after filling
if pr_note: prompt += "\n\n" + pr_note        # unchanged, after filling
```

- `bash_grants=None`: reviewer sessions get no toolkit grants. For a command toolkit the slot
  resolves to `""` and `fill_prompt` drops its line; mcp-tools-py keeps its fragment.
- "Review Plan Reviewer" has no slot → `resolve_prompt_slots` returns `{}` and loads no toolkit.
- Task-application branch (`tasks is not None`): the resume prompt gets one clause so the
  last instruction the reviewer sees asks for the checks. Before, the prompt went straight
  from the edits to the report. New resume prompt text (`reviewer.py`, the
  `else` branch; task lines appended as today):

  ```
  Apply the following fixes now with the `mcp-workspace` tools (`edit_file`, `save_file`, `delete_this_file`). After the edits, run the checks the Fixes section of the review prompt asks for, if any (its check instructions and the tests of the code you changed). Then begin your final message with one line per task, in order: `applied` or `not applied: <reason>`. Then re-emit your structured report:
  ```

  Keep it language-neutral; no slot here (the slot was filled in the fresh-review prompt).
  The clause is conditional ("if any") because `_run_reviewer` serves both lanes
  (`REVIEW_PLAN` and `REVIEW_IMPLEMENTATION`): the plan reviewer's Fixes section asks for
  no checks, so for it the clause asks for nothing.

## Prompt texts (`prompts.md`)

Shared override sentence, used verbatim in both prompts:

```
Do not run the full test suite, even if the project's rules or the instructions above ask for it; CI re-runs everything after the push.
```

**Review Implementation Reviewer** — replace the `**Fixes:**` paragraph with:

```
**Fixes:** Only implement changes when you are explicitly given a follow-up task list in this
prompt. When tasked, apply each task with the `mcp-workspace` tools (`edit_file`,
`save_file`, `delete_this_file`) and keep changes minimal and in scope. Only after applying a
task list, never in a review-only turn, run the checks:

[check_instructions]

Run only the tests of the code you changed. Do not run the full test suite, even if the project's rules or the instructions above ask for it; CI re-runs everything after the push.

Then re-emit the structured report. Start that report with one line per task, in order:
`applied` or `not applied: <reason>`. These outcome lines are the one allowed exception to
"No preamble". When no task list is given, review only — do not modify any files.
```

**CI Fix Prompt** — directly after the `[check_instructions]` line (keep the slot on its own line,
keep Task step 3 unchanged), add a blank line and:

```
Re-run the failing checks named in the problem description (tests, lint or other jobs) and the tests of the code you changed. Do not run the full test suite, even if the project's rules or the instructions above ask for it; CI re-runs everything after the push.
```

Both texts stay language-neutral: no `pylint`, `pytest`, `mypy`, "python project" or
mcp-tools-py tool names.

## Docs (`docs/configuration/toolkits.md`)

Add two bullets to the notes under "Step-to-request table" (after the "No toolkit grants" bullet):

```
- Review fix turns run in the reviewer session, which has no toolkit grants: with a command
  toolkit the reviewer prompt's `[check_instructions]` slot is empty, so review fixes run no
  checks there; CI runs them after the push.
- CI fix turns get the `implement_final` grants, which are exact argv strings: with a command
  toolkit the only test command the session may run is the whole `test@quick` suite, so the
  CI Fix prompt's "do not run the full test suite" cannot be followed there — the session
  either runs that suite or no tests; CI runs them after the push.
```

## Tests (write first)

`tests/prompts/test_workflow_prompt_text.py`:
- Add `"Review Implementation Reviewer": "[check_instructions]"` to `_SLOTTED_PROMPTS`
  (also runs `test_slot_on_own_line` and `test_slotted_prompt_is_language_neutral`).
- Add constants:
  - `_NO_FULL_SUITE = "Do not run the full test suite, even if the project's rules or the instructions above ask for it; CI re-runs everything after the push."`
    (the shared override sentence; "the project's rules" covers rules in the session
    context, e.g. `.claude/CLAUDE.md`, which are not above the sentence).
  - `_CI_FIX_RERUN_SCOPE = "Re-run the failing checks named in the problem description (tests, lint or other jobs) and the tests of the code you changed."`
- `test_fix_prompts_forbid_full_suite`, parametrized over `"CI Fix Prompt"` and
  `"Review Implementation Reviewer"`: `_NO_FULL_SUITE in _load(name)`.
- `test_ci_fix_prompt_reruns_failing_and_changed`: `_CI_FIX_RERUN_SCOPE in _load("CI Fix Prompt")`.

`tests/workflows/review/test_reviewer.py`:
- `test_fresh_review_fills_slots_before_notes`: monkeypatch `reviewer.get_prompt` to return
  `"HEADER\n[check_instructions]\nTAIL"` and `reviewer.resolve_prompt_slots` to a mock returning
  `{"check_instructions": "CHECKS"}`; call `_call(pr_note="PR [check_instructions]")`. Assert:
  - `"HEADER\nCHECKS\nTAIL"` in the prompt;
  - the prompt ends with `"PR [check_instructions]"` (the note is not substituted);
  - the resolver was called with `(..., Path("/p"), "claude", None)`.
- `test_task_resume_prompt_asks_for_checks`: `_call(tasks=["fix x"], session_id="rev-1")`;
  assert the prompt sent to `prompt_llm` contains
  `"After the edits, run the checks the Fixes section of the review prompt asks for, if any (its check instructions and the tests of the code you changed)."`
  (pin it as a module constant in the test file). Parametrize over `REVIEW_IMPLEMENTATION`
  and `REVIEW_PLAN` (`config=`): the same conditional clause goes to both lanes.

Update the existing resume-prompt test at `tests/workflows/review/test_reviewer.py:619`: it
asserts `"After the edits, begin your final message"`, but the checks clause now sits between
those words. Assert `"Then begin your final message"` instead (keep the
`prompt.index("After the edits") < prompt.index("- Fix foo.py:1")` ordering check). Other
existing tests are unaffected: the `mock_llm` fixture's template has no slot.

## DATA

`_run_reviewer` still returns the `LLMResponseDict` from `prompt_llm`; only the prompt string
it sends on a fresh review changes.
