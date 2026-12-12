# Summary: split large test files in `tests/workflow_steps` and `tests/workflow_utils` (#1771)

Part of epic #1629. Three test files are over 650 lines:

| File | Lines (2026-12-12) |
|------|-------------------|
| `tests/workflow_steps/test_rebase.py` | 728 |
| `tests/workflow_steps/test_commit.py` | 685 |
| `tests/workflow_utils/test_commit_operations.py` | 653 |

No source file changes. Goal: every original and new file well below 650 lines.

## Rules

Pure move of whole top-level statements, by hand (not `move_symbol`). Follow
`.claude/knowledge_base/refactoring_principles.md` and
`docs/processes-prompts/refactoring-guide.md`.

Allowed edits besides moved code:
- import statements
- splitting / writing module docstrings for the new files
- verbatim copies of the 5 rebase autouse fixtures and the constants `_MODULE`, `_FULL_SHA`, `_probe`
- deleting the duplicate `TestParseLLMCommitResponse` from `test_commit_operations.py` (and its import)
- a new `class TestGenerateCommitMessageWithLLM:` line plus a copy of its docstring in `test_commit_operations_llm_errors.py`

Anything else is a code change and is not allowed.

## Architectural / design changes

None in `src/`. In the test tree:

- **Rebase integration tests move to the implement package.** `TestRebaseIntegration` calls
  `run_implement_workflow`, so it moves to `tests/workflows/implement/test_core_rebase.py`.
  The import-linter contract `test_module_independence` keeps `tests.workflows` and
  `tests.workflow_steps` independent: the new file **copies** the 5 autouse fixtures and the
  3 constants; it does not import them from `tests.workflow_steps.test_rebase`.
  `tests/workflows/implement/conftest.py` adds its autouse stubs (`_stub_branch_head`,
  `_stub_head_sha`, `_stub_task_checks`) to these tests. None of them patches
  `_attempt_rebase_and_push`, and `_stub_head_sha` patches `implement.core.get_latest_commit_sha`,
  not the `workflow_steps.rebase` one patched by `mock_branch_check`, so there is no clash.
- **Rebase fixtures are copied per file, not shared via conftest.** An autouse conftest in
  `tests/workflow_steps/` would also hit the real-git tests `test_rebase_line_endings.py` and
  `test_rebase_branch_moved.py`. Precedent: `test_rebase_outcome_flags.py` already carries the
  same 5 fixtures.
- **Silent trap:** without the 5 fixtures, some rebase tests still pass while calling the real
  `check_base_branch_on_origin`. Every new rebase file must contain all 5 fixtures and all 3
  constants (the fixtures use the constants; `TestMissingBaseGuard` requests
  `mock_check_base_on_origin` by name).
- **Commit formatter tests** get their own file, next to the existing
  `test_commit_format_best_effort.py`.
- **Commit-message LLM error tests** get their own file, next to the existing
  `test_commit_operations_parsing.py` and `test_commit_operations_default_args.py`.

## Technique (KISS)

For each new file:
1. Copy the original's header block verbatim (docstring, imports, and for rebase the
   constants + 5 fixtures), then adjust only the module docstring.
2. Cut the listed whole classes / tests from the original and paste them unchanged.
3. Run `mcp__mcp-tools-py__run_ruff_fix` with `select=["F401"]` to drop unused imports in the
   original and the new file, then `mcp__mcp-tools-py__run_format_code`.

Verification specific to this issue:
- `--collect-only -q -n 0` test count per original file before the move equals the sum over the
  original and its new file(s) after the move (minus 1 in step 3 for the deleted duplicate).
- `mcp__mcp-workspace__check_file_size(max_lines=650)` passes for every original and new file.
- Compact diff (`mcp__mcp-workspace__git` `diff`) shows only moves, imports and the allowed edits.

## Files

Created:
- `tests/workflow_steps/test_rebase_guards.py`
- `tests/workflows/implement/test_core_rebase.py`
- `tests/workflow_steps/test_commit_formatters.py`
- `tests/workflow_utils/test_commit_operations_llm_errors.py`

Modified:
- `tests/workflow_steps/test_rebase.py`
- `tests/workflow_steps/test_commit.py`
- `tests/workflow_utils/test_commit_operations.py`

Unchanged on purpose: `vulture_whitelist.py` comments naming these files (they remain true),
`.importlinter`, `tach.toml`, all conftests, all of `src/`.

## Steps

1. `step_1.md` — split `tests/workflow_steps/test_rebase.py` (3 files).
2. `step_2.md` — split `tests/workflow_steps/test_commit.py`.
3. `step_3.md` — split `tests/workflow_utils/test_commit_operations.py` and delete the duplicate.

Each step is one commit and leaves all tests green. The steps are independent of each other.
