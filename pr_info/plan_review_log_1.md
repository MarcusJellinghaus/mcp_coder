# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

`pr_info/steps/step_5.md:37` — medium — The "No test lost" check runs `git diff <base>...HEAD` before step 5 is committed, so step 5's own changes (the 11 prompt tests moved to `test_prompt.py` and the deletion of `test_llm_steps.py`) are not in the diff. It would find 20 matching removed/added tests, not the 27 + 4 that line 40 expects, and step 5's own move would go unchecked. Fix: diff `<base>` against the working tree (`git diff <base> -- tests/workflows/rebase`), or run this check after the commit.
`pr_info/steps/step_5.md:42` — medium — The compact-diff check has the same `<base>...HEAD` range, so the step 5 changes are not reviewed. Fix: diff `<base>` against the working tree, or run it after the commit.
`pr_info/steps/step_4.md:55` — low — The list of imports to remove from `test_llm_steps.py` is wrong. It names `MagicMock`, which `TestMarkerFilterText` still uses. It leaves out `pytest`, whose only remaining use (`pytest.LogCaptureFixture`) is in the session tests that move out. Fix: drop the hand list and remove whatever ruff reports as unused (F401), as `summary.md:41` already says for `rebase.py`.

**Decisions**:

tasks

- In pr_info/steps/step_5.md:37, change the 'No test lost' check so it covers step 5's own uncommitted changes: diff `<base>` against the working tree (e.g. `git diff <base> -- tests/workflows/rebase`) instead of `<base>...HEAD`, and make sure the expected counts at line 40 match that range.
- In pr_info/steps/step_5.md:42, change the compact-diff review check the same way: diff `<base>` against the working tree instead of `<base>...HEAD`, so step 5's changes get reviewed.
- In pr_info/steps/step_4.md:55, remove the hand-written list of imports to drop from `test_llm_steps.py` (it wrongly names `MagicMock` and leaves out `pytest`). Replace it with an instruction to remove whatever imports ruff reports as unused (F401), matching summary.md:41.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-09

**Findings**:

`pr_info/steps/step_2.md:53` — low — Step 2 says to edit the `conftest.py` imports first ("Tests first"), before `move_symbol` runs in HOW 4, and then to "Check whether `move_symbol` already did this", which can't happen in that order. Fix: drop the sentence, or run `move_symbol` first and hand-edit only the imports it did not rewrite.

**Decisions**:

tasks

- In pr_info/steps/step_2.md:53, remove the contradictory sentence "Check whether `move_symbol` already did this". The conftest.py imports are edited before `move_symbol` runs in HOW 4, so that check can't happen at that point.

**Changes**:

applied
applied

## Round 3 — 2026-12-09

**Findings**:

I checked all six plan files against the issue and the current source and tests. I found nothing at critical or high severity: the symbol groups, patch retargets, conftest imports, test counts (31 tests moved: 27 + 4) and step order all match the code. No files were modified.

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
