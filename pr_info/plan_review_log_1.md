# review-plan review log 1

## Round 1 — 2026-12-06

**Findings**:

pr_info/steps/step_2.md:21 — high — The expected result "1 test collected, skipped" is wrong when Qt is missing. The module-level `pytest.importorskip` skips the whole module during collection, so no test item is created. The run reports "collected 0 items / 1 skipped" and exits with code 5 (NO_TESTS_COLLECTED). The pytest source confirms this: `Session.testscollected = len(items)`, and `_main` returns NO_TESTS_COLLECTED when that is 0. Restate the green state as "0 collected, 1 module skipped (skip reason names `pytestqt`), exit code 5 expected in this Qt-less run".
pr_info/steps/step_2.md:149 — high — Check 1 says to write `.blocked.txt` and stop "if 0 tests are collected", and that is exactly what a correct implementation produces in this issue's Qt-less run. The implementer would block on a correct state. Change the gate to look for one skipped module from `tests/hub/ui/test_qt_smoke.py`, accept exit code 5, and block only on a collection error or a failure.
pr_info/steps/step_2.md:144 — medium — The DATA line repeats the wrong count ("1 collected, 1 skipped"). It should say 0 collected and 1 skipped at module level, and match the corrected wording at line 21 and line 149.

**Decisions**:

tasks

- In pr_info/steps/step_2.md:21, change the expected green state from '1 test collected, skipped' to: 0 items collected, 1 module skipped at collection by the module-level pytest.importorskip (skip reason names pytestqt), and exit code 5 (NO_TESTS_COLLECTED) is expected in this Qt-less run.
- In pr_info/steps/step_2.md:149, rewrite Check 1. Drop the rule to write .blocked.txt and stop when 0 tests are collected. The check passes when tests/hub/ui/test_qt_smoke.py is reported as one skipped module, and exit code 5 counts as a pass. Write .blocked.txt and stop only on a collection error or a test failure.
- In pr_info/steps/step_2.md:144, change the DATA line from '1 collected, 1 skipped' to '0 collected, 1 skipped at module level' so it matches lines 21 and 149.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-06

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
