# Step 1 — split `tests/hub/core/actions/test_sessions.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> This is a pure move: cut and paste whole top-level statements unchanged. The
> only allowed edits are imports, the two module docstrings, and the helper
> copies listed below. Make one commit.

## Precondition

The anchors named below exist in `tests/hub/core/actions/test_sessions.py`. If any
anchor is missing, write one line to `pr_info/.blocked.txt` and stop.

Before cutting, run `--collect-only -q -n 0` on `tests/hub/core/actions/test_sessions.py`
on the current branch and record that count (N). N is the binding baseline.

## WHERE

- Modify: `tests/hub/core/actions/test_sessions.py`
- Create: `tests/hub/core/actions/test_sessions_open.py`

## WHAT

**Moved block:** from the banner `# ==== open_session` (line ~358, followed by
`ISSUE_KEY`, `STATUS`, `_FakeOpen`) to the end of the file (`test_open_rate_limit_propagates`,
line ~728). This takes the open-session, show-session (`_FakeShow`) and open-run
tests, plus their helpers `_open_row`, `_open_ctx` and `_launch_lines`.

**Stays:** lines 1–~356, ending with `test_run_waits_for_sessions_lock_before_assessing`.
This includes `_assessment` and `_FakeG2`, which only the delete tests use.

**Copied** unchanged into the new file, in this order:
1. `FOLDER`
2. `WORKSPACE_BASE`
3. the autouse fixture `_locks_free`, with its decorator
4. `_cell`
5. `_row`
6. `_ctx`
7. `_forbid_subprocess`

**Docstrings:**
- `test_sessions.py`: `"""Tests for hub.core.actions.sessions: ``delete_session_folder``."""`
- `test_sessions_open.py`: `"""Tests for hub.core.actions.sessions: ``open_session`` and ``show_session``."""`

## HOW

Layout of the new file:
1. docstring
2. verbatim copy of the original import block (`from __future__` … `from tests.hub.session_fixtures import …`)
3. copied helpers
4. moved block

No `pytestmark` and no other autouse fixtures exist, so there is nothing else to carry.

## ALGORITHM

```
cut the moved block from test_sessions.py; paste it at the end of test_sessions_open.py
build test_sessions_open.py header = docstring + import block + copied helpers
split the module docstring as above
run_ruff_fix(select=["F401"], target_directories=["tests/hub/core/actions"]); run_format_code
collect-only -q -n 0 on both files -> counts must add up to the recorded N
check_file_size(max_lines=650) lists neither file; run the project's checks; commit
```

## DATA

- Reference test counts at e6109646: `test_sessions.py` 18, `test_sessions_open.py` 30
  (N = 48). If tests were added upstream, a mismatch with these figures is expected;
  the check is the sum against the recorded N. Never change the moved code to make
  the numbers match.
- `_locks_free` is present in `test_sessions_open.py`.
- Expected sizes: about 330 and 460 lines.

## Commit

`refactor(tests): split hub actions/test_sessions.py into open/show file`
