# Step 5 — split `tests/icoder/ui/test_app_branch_info.py`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_5.md`) exactly. Pure move; only imports, module
docstrings and the copied `pytestmark` line are added. Produce one commit.

## Precondition
Run `--collect-only -q -n 0 tests/icoder/ui/test_app_branch_info.py`. If the
count is not 22, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- New: `tests/icoder/ui/_branch_info_helpers.py`
- New: `tests/icoder/ui/test_app_branch_info_pr_fetch.py` (must stay in `ui/`:
  only `ui/conftest.py`'s `make_icoder_app` accepts `runtime_info=`)
- Modified: `tests/icoder/ui/test_app_branch_info.py`

## WHAT
- `_branch_info_helpers.py`: one-line module docstring,
  `from __future__ import annotations`, imports (`UTC`, `datetime`, `Path`,
  `Static`, `RuntimeInfo`, `ICoderApp`, `BranchInfoBar`, `BranchInfo`), and
  moved unchanged:
  - `_make_branch_info(*, branch: str | None = "main", is_dirty: bool = False, issue_number: int | None = None, issue_title: str | None = None, status_label: str | None = None) -> BranchInfo`
  - `_branch_zone(app: ICoderApp, zone: str) -> str`
  - `_make_runtime_info(project_dir: Path) -> RuntimeInfo`
- `test_app_branch_info_pr_fetch.py`: one-line module docstring (PR-fetch
  races and stale workers), original import block + helper imports,
  `pytestmark = pytest.mark.textual_integration` (copied), and these 8 tests
  moved unchanged, in their original order:
  1. `test_pr_result_dropped_when_toggle_flipped_off_during_refresh_pr_button_fetch`
  2. `test_branch_change_kicks_pr_fetch`
  3. `test_pr_fetch_race_stale_result_dropped`
  4. `test_pr_fetch_race_via_2s_tick_dropped_on_toggle_off`
  5. `test_pr_result_none_clears_stale_pr_number`
  6. `test_stale_pr_worker_exception_does_not_set_failed_flag`
  7. `test_stale_pr_worker_success_does_not_mutate_state`
  8. `test_toggle_on_while_worker_in_flight_does_not_duplicate`
- Original keeps 14 tests, including `test_failed_fetch_shows_question_mark`
  (it sits between moved tests 2 and 3 — leave it in place), and imports the
  three helpers.

## HOW
- Both test files: `from tests.icoder.ui._branch_info_helpers import _branch_zone, _make_branch_info, _make_runtime_info`.
- Remove unused imports (ruff `F401` fix), then format.

## ALGORITHM
```
create helper module with 3 helpers
create pr_fetch file: docstring, imports, pytestmark, 8 tests
delete helpers + 8 tests from original; import helpers
drop unused imports; format; verify
```

## DATA
Test counts: original 14 + pr_fetch 8 = 22.

## Verification
- `--collect-only -q -n 0` on both files: 14 + 8.
- Both test files carry `pytestmark = pytest.mark.textual_integration`.
- `markers=["textual_integration"]` on both files passes (no CI job runs it).
- `check_file_size(max_lines=650)` does not list either file.
- `run_lint_imports_check` and `run_tach_check` pass (once for the PR: covers
  all new `tests.icoder[.ui]._*_helpers` modules).
- Project checks per CLAUDE.md.
