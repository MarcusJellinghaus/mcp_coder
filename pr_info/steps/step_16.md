# Step 16: `fix-ci` / `fix-conflict` outcome lines

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_16.md`.
These commands get no start line and no end line, only outcome lines. Tests
first (`tests/workflows/fix_conflict/test_output_lines.py`), then the code. Run
the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflows/fix_conflict/core.py`
- `src/mcp_coder/workflows/rebase_automated.py` (`rebase_with_llm_fallback`)
- `src/mcp_coder/workflows/fix_ci/core.py`
- New test: `tests/workflows/fix_conflict/test_output_lines.py` (fix-conflict)
- New test: `tests/workflows/fix_ci/test_output_lines.py` (fix-ci)
- Extended test: `tests/workflows/rebase/test_rebase_automated.py`
  (`rebase_with_llm_fallback`, mirroring `workflows/rebase_automated.py`)

## HOW

- `fix_conflict/core.py`: `logger.info("Rebase attempt result: %s", …)` →
  `logger.log(OUTPUT, "Rebase result: %s", outcome.reason)`;
  `mergeable_state still unknown after poll cap but rebase succeeded - returning
  to status-10` → OUTPUT.
- `rebase_automated.py`: `Git-only rebase ended with %s - trying the LLM rebase`
  → OUTPUT (shared with review-implementation's after-round rebase).
- `fix_ci/core.py`: `New commits were pushed; refreshing PR description` → OUTPUT.
- `run_rebase_workflow` lines (interactive `rebase`) unchanged.
- The CI result and the label line come from steps 2 and 3.

## ALGORITHM

None.

## DATA

Unchanged.

## Tests

Reuse the mocks of `tests/workflows/fix_conflict/`, `tests/workflows/fix_ci/`
and `tests/workflows/rebase/`. Each exact-set test captures with
`caplog.set_level(OUTPUT)` and compares the in-order list of `r.getMessage()`
for `r.levelno == OUTPUT` by **equality**, which checks the no-duplicates rule.
Neither command has a start line, so in both exact-set tests **no** OUTPUT line
matches `SECTION_PATTERN`.

`tests/workflows/fix_conflict/test_output_lines.py`:

- fix-conflict, rebase ok, state `clean` → OUTPUT `Rebase result: ok` and the label
  line; no OUTPUT line matches `SECTION_PATTERN`.
- **Exact OUTPUT set** (`test_fix_conflict_output_line_set`), its unusual case:
  `rebase_with_llm_fallback` mocked → ok, `_poll_mergeable_state` → `unknown`,
  `auto_merge=False`, `IssueManager` mocked (`apply_final_label` real). Expected
  list, exactly:

  ```
  Rebase result: ok
  mergeable_state still unknown after poll cap but rebase succeeded - returning to status-10
  Successfully updated issue #<n> label: <fixing merge conflict> → <pr created>
  ```

`tests/workflows/fix_ci/test_output_lines.py`:

- fix-ci with new commits pushed → `New commits were pushed…` at OUTPUT.
- **Exact OUTPUT set** (`test_fix_ci_output_line_set`), CI failure, then a fix,
  with auto-merge: `auto_merge=True`, `update_issue_labels=True`;
  `check_and_fix_ci` runs for real with its externals patched
  (`tests/ci_fix_drive.py` `patch_ci_fix_externals`): the first poll returns a
  `failure` run, one fix attempt pushes a new commit, the next poll returns
  `success`. `run_auto_merge` runs for real with its own CI poll returning
  `success` on the verified SHA and the merge mocked → `merged`;
  `IssueManager` mocked (`apply_final_label` real). Expected list, exactly:

  ```
  CI run completed with conclusion: failure (sha: <sha1>)
  CI fix attempt 1/4 (sha: <sha1>)
  CI_PASSED: Pipeline succeeded (sha: <sha2>)
  New commits were pushed; refreshing PR description
  Auto-merge: squash-merging PR #<pr> at <sha2>
  Auto-merge: PR #<pr> merged
  Successfully updated issue #<n> label: <fixing ci> → <merged>
  Auto-merge outcome: merged
  ```

  (Take the `Auto-merge: …` texts and their order from `workflow_steps/merge.py`
  as it logs them today; only their presence and order are asserted, not new
  wording.) Exactly one `CI_PASSED` record is at OUTPUT, from
  `check_and_fix_ci`; the auto-merge poll's `CI_PASSED` record is at INFO
  (assert it is present among the `r.levelno == logging.INFO` records), so a
  fix-ci run with auto-merge prints one set of CI result lines.

`tests/workflows/rebase/test_rebase_automated.py` (extend the existing module):

- `rebase_with_llm_fallback` with git-only `conflict` → `Git-only rebase ended with
  conflict - trying the LLM rebase` at OUTPUT.

Update existing tests asserting `Rebase attempt result`.
