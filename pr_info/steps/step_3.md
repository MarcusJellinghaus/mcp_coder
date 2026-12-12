# Step 3 — split `tests/hub/core/test_history.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> This is a pure move: cut and paste whole top-level statements unchanged. The
> only allowed edits are imports, the new-file docstring, and the helper copies
> listed below. Make one commit.

## Precondition

The anchors named below exist in `tests/hub/core/test_history.py`. If any anchor
is missing, write one line to `pr_info/.blocked.txt` and stop.

Before cutting, run `--collect-only -q -n 0` on `tests/hub/core/test_history.py`
on the current branch and record that count (N). N is the binding baseline.

## WHERE

- Modify: `tests/hub/core/test_history.py`
- Create: `tests/hub/core/test_history_load.py`

## WHAT

**Moved block:** from the banner `# --- load_history ---` (line ~354) to the end
of the file (`test_load_history_repo_not_configured`, line ~666). It contains:
- `KEY`, `JOB`, `PAUSED_UNTIL`
- `FakeIssueManager`, `FakeClient`, `ClientFactory`
- `_registry`, `_named`
- `EVENTS`, `OWN_BUILD`, `UNNAMED_BUILD`, `BUILDS`, `EXPECTED_EVENTS`, `NOTE`
- `Fakes` and `fixture_fakes`
- `_load`, `_builds_only`, `_events_only`
- all `load_history` tests, including `test_rate_limit_text_without_reset`, which sits inside the range

**Stays:** lines 1–~352, the pure-function tests ending with `test_entry_text`.
`_entry` and `_local` stay. The module docstring stays unchanged.

**Copied** unchanged into the new file, in this order: `T0`, `_iso`, `_event`, `_build`.

**Docstring:** `test_history_load.py`: `"""Tests for hub.core.history: ``load_history`` with faked GitHub and Jenkins."""`

## HOW

Layout of the new file:
1. docstring
2. verbatim copy of the original import block (`from __future__` … `from tests.hub.conftest import make_repo_ref`)
3. copied helpers
4. moved block

Patches go through the `history` module object, so the patch targets are unchanged.

## ALGORITHM

```
cut the moved block from test_history.py; paste it at the end of test_history_load.py
add docstring + import block + T0/_iso/_event/_build on top of the new file
run_ruff_fix(select=["F401"], target_directories=["tests/hub/core"]); run_format_code
collect-only -q -n 0 on both files -> counts must add up to the recorded N
check_file_size(max_lines=650) lists neither file; run the project's checks; commit
```

## DATA

- Reference test counts at e6109646: `test_history.py` 38, `test_history_load.py` 13
  (N = 51). If tests were added upstream, a mismatch with these figures is expected;
  the check is the sum against the recorded N. Never change the moved code to make
  the numbers match.
- Expected sizes: about 340 and 380 lines.

## Commit

`refactor(tests): move hub load_history tests to test_history_load.py`
