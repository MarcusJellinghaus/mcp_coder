# Summary: split large test files in `tests/workflows/implement` (#1772)

Part of epic #1629 (split all files over 650 lines). Tests only; no source change.

## Goal

Three test files are over 650 lines:

| File | Lines | Tests |
|------|-------|-------|
| `tests/workflows/implement/test_task_processing.py` | 725 | 21 |
| `tests/workflows/implement/test_core_workflow.py` | 706 | 16 |
| `tests/workflows/implement/test_finalisation.py` | 655 | 19 |

Each is split by moving whole tests/classes into one new file, so that every
original and new file is well below 650 lines.

## Rules

Pure move. Follow `.claude/knowledge_base/refactoring_principles.md`,
`docs/processes-prompts/refactoring-guide.md` and the cross-cutting traps in
#1629. Move **by hand as whole statements**, not with `move_symbol`.

Allowed edits besides the moved code:
- import statements (add to the new file, remove imports left unused in the original);
- splitting a module docstring / a docstring for each new module;
- moving tests out of a class into a new class: a new `class` line plus a
  one-line docstring for `TestProcessSingleTaskFailures` and
  `TestRunFinalisationCommitMessage`;
- verbatim copies of the helpers/fixtures named in the steps;
- the stale file name in one comment of `test_core_failure_routing.py`.

Anything else is a code change: write one line to `pr_info/.blocked.txt` and stop.

## Architectural / design changes

None to production code. Test layout only:

- **Task processing:** the failure-path tests of `process_single_task` get their
  own module (`test_task_processing_failures.py`). The new module reuses the
  shared helpers `_project`, `_make_llm_response` and `TRACKER_ALL_DONE` by
  importing them from `test_task_processing` — the same pattern the sibling
  `test_task_processing_*.py` files already use. The file-local autouse fixture
  `_tracker_count_always_decreases` is deliberately **not** copied: every moved
  failure path returns before the progress gate, so it would be dead setup.
- **Core workflow:** the run_guarded safety-net tests get their own module
  (`test_core_safety_net.py`), following the precedent of
  `test_core_sigterm.py`: the patch-target constants `_DELIBERATE_HANDLER` /
  `_NET_HANDLER` are copied (they stay in the original too), and the file-local
  autouse `_stub_final_check` is copied verbatim (silent-trap guard).
- **Finalisation:** the commit-message-source tests of `run_finalisation` get
  their own module (`test_finalisation_commit_message.py`) with a verbatim copy
  of that file's `_make_llm_response` helper (its signature differs from the
  task-processing helper of the same name — do not import the wrong one).
- Shared autouse stubs in `tests/workflows/implement/conftest.py` apply to the
  new files unchanged. No fixture moves into a conftest. None of the files has
  `pytestmark`.

## Files

Created:
- `tests/workflows/implement/test_task_processing_failures.py`
- `tests/workflows/implement/test_core_safety_net.py`
- `tests/workflows/implement/test_finalisation_commit_message.py`

Modified:
- `tests/workflows/implement/test_task_processing.py`
- `tests/workflows/implement/test_core_workflow.py`
- `tests/workflows/implement/test_finalisation.py`
- `tests/workflows/implement/test_core_failure_routing.py` (one comment line)

Unchanged on purpose: `vulture_whitelist.py`, `docs/tests/*`,
`tests/workflows/implement/conftest.py`, all of `src/`.

## Steps

1. `test_task_processing.py` → `test_task_processing_failures.py`
2. `test_core_workflow.py` → `test_core_safety_net.py` (+ comment fix)
3. `test_finalisation.py` → `test_finalisation_commit_message.py`

The steps are independent; each is one commit.

## Test-driven development

Not applicable: this is a pure move of existing tests. Each step's "test" is
proof that nothing was lost — the collect-only count of the original file
before the move equals original + new file after
(`--collect-only -q -n 0`), and the moved tests pass in their new file.

## Acceptance criteria (from the issue)

- `check_file_size(max_lines=650)` passes for every original and new file.
- Compact diff shows only moves, imports and the allowed edits.
- No test lost: 21 → 10 + 11, 16 → 10 + 6, 19 → 15 + 4.
- `_stub_final_check` present in `test_core_safety_net.py`.
- mypy, ruff, pytest (unit), pylint, vulture, lint-imports, tach pass.
