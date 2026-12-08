# Step 8 — `step_name` in the shared helpers: CI, PR description refresh, commit message

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`.
> TDD: write the tests first, then the code. Add exactly one `step_name=` line per call — no
> other edits. Run format, mypy, ruff, the targeted unit tests for `tests/workflow_steps/` and
> `tests/workflow_utils/`, and `check_file_size` (`workflow_steps/ci.py` is at 724/750,
> `tests/workflow_steps/test_ci.py` at 744/750 — don't add tests there). One commit.

## WHERE

- `src/mcp_coder/workflow_steps/ci.py` — `_run_ci_analysis` (~line 133), `_run_ci_fix` (~line 226).
- `src/mcp_coder/workflow_steps/pr_description.py` — `refresh_pr_description` (~line 213).
- `src/mcp_coder/workflow_utils/commit_operations.py` — `generate_commit_message_with_llm` (~line 186).
- New: `tests/workflow_steps/test_step_names.py` — `ci.py` cases only
  (`tests/workflow_steps/test_ci.py` is at 744/750).
- PR description refresh case: in the existing `tests/workflow_steps/test_pr_description.py`
  (mirrors `workflow_steps/pr_description.py`).
- Commit-message case: under `tests/workflow_utils/` (mirrors `workflow_utils/commit_operations.py`),
  in the existing `tests/workflow_utils/test_commit_operations.py`.

## WHAT / HOW

| call | add |
|---|---|
| `_run_ci_analysis` | `step_name=f"ci_analysis_{fix_attempt + 1}",` (same as its `store_session`) |
| `_run_ci_fix` | `step_name=f"ci_fix_{fix_attempt + 1}",` |
| `refresh_pr_description` | `step_name="pr_description_refresh",` |
| `generate_commit_message_with_llm` | `step_name="commit_message",` |

These helpers are shared by several workflows; the workflow name comes from the context variable
(step 1), not from a parameter.

## ALGORITHM

None — one keyword argument per call.

## DATA

No signature or return changes.

## Tests (write first)

Reuse the mocking patterns of `tests/workflow_steps/test_ci.py`, the existing
`pr_description` tests and the `commit_operations` tests.

`tests/workflow_steps/test_step_names.py`:
- `_run_ci_analysis` with `fix_attempt=0` → `step_name == "ci_analysis_1"`;
  `_run_ci_fix` with `fix_attempt=1` → `"ci_fix_2"`.

`tests/workflow_steps/test_pr_description.py`:
- `refresh_pr_description` → `"pr_description_refresh"`.

`tests/workflow_utils/test_commit_operations.py`:
- `generate_commit_message_with_llm` → `"commit_message"`.

Adjust existing exact-kwargs assertions if they break (edits only in near-limit files).
