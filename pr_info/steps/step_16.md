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
- New test: `tests/workflows/fix_conflict/test_output_lines.py`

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

## Tests (`tests/workflows/fix_conflict/test_output_lines.py`)

Reuse the mocks of `tests/workflows/fix_conflict/` and `tests/workflows/fix_ci/`.

- fix-conflict, rebase ok, state `clean` → OUTPUT `Rebase result: ok` and the label
  line; no OUTPUT line matches `SECTION_PATTERN`.
- fix-conflict, state `unknown` with rebase ok → the `mergeable_state still unknown…`
  line at OUTPUT.
- `rebase_with_llm_fallback` with git-only `conflict` → `Git-only rebase ended with
  conflict - trying the LLM rebase` at OUTPUT.
- fix-ci with new commits pushed → `New commits were pushed…` at OUTPUT (in the
  existing `tests/workflows/fix_ci/test_core.py` style).

Update existing tests asserting `Rebase attempt result`.
