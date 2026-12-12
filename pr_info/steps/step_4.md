# Step 4 — split `tests/hub/core/assess/test_next_action.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> This is a pure move: cut and paste whole top-level statements unchanged. The
> only allowed edits are imports, new-file docstrings, and the new helper module
> `next_action_rows.py`. Make one commit. This is the last step, so also run the
> full unit suite once.

## Precondition

The anchors named below exist in `tests/hub/core/assess/test_next_action.py`. If
any anchor is missing, write one line to `pr_info/.blocked.txt` and stop.

Before cutting, run `--collect-only -q -n 0` on `tests/hub/core/assess/test_next_action.py`
on the current branch and record that count (N). N is the binding baseline.

## WHERE

- Modify: `tests/hub/core/assess/test_next_action.py`
- Create:
  - `tests/hub/core/assess/next_action_rows.py` (helper module, not collected)
  - `tests/hub/core/assess/test_next_action_status.py`
  - `tests/hub/core/assess/test_contributors.py`

## WHAT

**Helper block** → `next_action_rows.py`: from `KEY: IssueKey = (DEFAULT_REPO, 1)`
(line ~85) to the end of `_row` (line ~250). It contains:
- constants: `KEY`, `S01B`, `S02`, `S03`, `S04`, `S10`, `S99`, `BUSY`, `SUMMARY_OK`, `ON`, `OFF`, `BOT_ON`, `BLOCKER`, `OTHER_BLOCKER`
- `_catalogue` and `CATALOGUE`
- helpers: `_assessment`, `_part`, `_sessions`, `_status_row`, `_facts`, `_ctx`, `_row`

Names stay unchanged. The `# pylint: disable=too-many-arguments` comments on
`_assessment` and `_ctx` stay.

**Contributor test** → `test_contributors.py`: `test_contributor_spec` (lines ~253–286).

**Status block** → `test_next_action_status.py`: from `test_fix_status_labels` (with
its `@pytest.mark.parametrize`, line ~496) to the end of the file
(`test_next_action_tooltip_has_no_session_lines`, line ~677).

**Stays** in `test_next_action.py`: from `SessionCase` (line ~289) to the end of
`test_launch_row_while_sessions_unknown` (line ~493). This includes `_closed_issue`
and `SESSION_CASES`. The module docstring stays unchanged.

**Docstrings:**
- `next_action_rows.py`: `"""Constants and row helpers shared by the ``NextActionContributor`` tests."""`
- `test_next_action_status.py`: `"""Tests for hub.core.assess.next_action: status, hold, bot, launch and turn rows."""`
- `test_contributors.py`: `"""Tests for hub.core.assess: the ``CONTRIBUTORS`` registry."""`

## HOW

1. Each new file and the trimmed original start with a docstring and a verbatim
   copy of the original import block (`from __future__` … `from tests.hub.session_fixtures import …`).
2. Each test file also gets this import. `_catalogue` is not imported, because only `CATALOGUE` uses it:
   ```python
   from tests.hub.core.assess.next_action_rows import (
       BLOCKER, BOT_ON, BUSY, CATALOGUE, KEY, OFF, ON, OTHER_BLOCKER,
       S01B, S02, S03, S04, S10, S99, SUMMARY_OK,
       _assessment, _ctx, _facts, _part, _row, _sessions, _status_row,
   )
   ```
3. F401 pruning then leaves each test file with only the names it uses.
4. `tests.hub.conftest` names (`NOW`, `DEFAULT_REPO`, `FnContributor`, …) are
   imported from `tests.hub.conftest` directly, never via `next_action_rows`. No re-exports.

## ALGORITHM

```
cut helper block -> next_action_rows.py; cut test_contributor_spec -> test_contributors.py
cut status block -> test_next_action_status.py; keep the session block in test_next_action.py
add docstring + import block (+ next_action_rows import in test files) to each file
run_ruff_fix(select=["F401"], target_directories=["tests/hub/core/assess"]); run_format_code
collect-only -q -n 0 on the three test files -> counts must add up to the recorded N
check_file_size(max_lines=650) lists none of the 4 files; run the final check list below; commit
```

## DATA

- Reference test counts at e6109646: `test_next_action.py` 24, `test_next_action_status.py` 30,
  `test_contributors.py` 1 (N = 55). `next_action_rows.py` collects nothing. If tests
  were added upstream, a mismatch with these figures is expected; the check is the
  sum against the recorded N. Never change the moved code to make the numbers match.
- Expected sizes:
  - `next_action_rows.py` about 220
  - `test_next_action.py` about 260
  - `test_next_action_status.py` about 230
  - `test_contributors.py` about 60

## Final check for the whole PR

1. `check_file_size(max_lines=650)` lists none of the 4 originals and 7 new files.
2. The compact diff against the base branch shows only moves, imports,
   docstrings, the helper copies and `next_action_rows.py`.
3. Collect-only over all 10 test files (4 originals + 6 new) gives the sum of the
   four counts recorded in the steps' preconditions (reference value at e6109646: 181).
4. Run, and get a pass from, each of these (the issue's acceptance criteria require all of them):
   - mypy (`run_mypy_check`)
   - ruff (`run_ruff_check`)
   - pylint (`run_pylint_check`)
   - vulture (`run_vulture_check`)
   - lint-imports (`run_lint_imports_check`)
   - tach (`run_tach_check`)
   - the full unit pytest suite (`run_pytest_check` with the CLAUDE.md unit marker filter)

## Commit

`refactor(tests): split hub assess/test_next_action.py with shared row helpers`
