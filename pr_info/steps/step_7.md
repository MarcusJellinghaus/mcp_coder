# Step 7 — `step_name` in create-plan, create-pr and rebase

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> TDD: write the tests first, then the code. Add exactly one `step_name=` line per call — no
> other edits to these files. Run format, mypy, ruff, the targeted unit tests for
> `tests/workflows/create_plan/`, `tests/workflows/create_pr/`, `tests/workflows/rebase/`,
> and `check_file_size` (`create_plan/core.py` 735, `create_pr/core.py` 719 of 750). One commit.

## WHERE

- `src/mcp_coder/workflows/create_plan/core.py` — `run_planning_prompts`, three `prompt_llm` calls
  (`response_1` ~line 245, `response_2` ~321, `response_3` ~369).
- `src/mcp_coder/workflows/create_pr/core.py` — `generate_pr_summary` (~line 262).
- `src/mcp_coder/workflows/rebase.py` — `_prompt_in_session` (~line 303).
- Tests, each in the package that mirrors its source module:
  `tests/workflows/create_plan/test_prompt_execution.py`,
  `tests/workflows/create_pr/test_generation.py`, `tests/workflows/rebase/test_llm_steps.py`.

## WHAT / HOW

| call | add |
|---|---|
| create_plan `response_1` | `step_name="plan_analysis",` |
| create_plan `response_2` | `step_name="plan_simplify",` |
| create_plan `response_3` | `step_name="plan_create",` |
| create_pr `generate_pr_summary` | `step_name="pr_summary",` |
| rebase `_prompt_in_session` | `step_name=step_name,` (its existing parameter: `conflict_{n}`, `conflict_{n}_retry`, `fix_{n}`) |

## ALGORITHM

None — one keyword argument per call.

## DATA

No signature or return changes.

## Tests (write first)

Add each test to the existing file of its module, reusing that file's mocking patterns:

- `tests/workflows/create_plan/test_prompt_execution.py`: `run_planning_prompts` happy path with
  `prompt_llm` patched → the three calls' `step_name` kwargs are
  `["plan_analysis", "plan_simplify", "plan_create"]`.
- `tests/workflows/create_pr/test_generation.py`: `generate_pr_summary` → `step_name == "pr_summary"`.
- `tests/workflows/rebase/test_llm_steps.py`: `_prompt_in_session(..., step_name="conflict_1")` →
  `prompt_llm` gets `step_name="conflict_1"`.

Adjust existing exact-kwargs assertions in those test folders if they break.
