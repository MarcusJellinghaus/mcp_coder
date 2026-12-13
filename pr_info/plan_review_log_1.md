# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

pr_info/steps/step_6.md:48 — medium — Branch-only cells get `notes=health_notes(health, since)`, with `since` read from `RowMemory.pr_unchanged_since`. Step 4 sends that field only for facts that have a `pr_number` and never clears it. An issue whose PR closed (now branch-only) would show a stale "unchanged since" time from the old PR. This also contradicts summary.md §3 ("Only cells with an open PR show the age line"). Pass `since=None` for branch-only cells and add a test for it.
pr_info/steps/step_1.md:36 — medium — Step 1 keeps `RECHECK`, `GRACE`, `UNKNOWN_RECHECK`, `UNKNOWN_RETRIES` and `is_final` in `pr_health.__all__` as re-exports "so existing imports keep working". refactoring_principles.md says "no re-exports for backward compatibility". Let `move_symbol` rewrite the callers to `pr_health_rules`. `pr_health.py` should import only the names it uses itself, and its `__all__` should drop the moved names.
pr_info/steps/summary.md:19 — low — The plan does not follow the issue's "Key set" decision (new `PollContext` field; engine_publish/engine_sources/engine change). It derives the keys from `ctx.snapshot.scope_rows` inside the source instead. The behaviour looks the same: `PollContext.snapshot` is `engine._snapshot`, and `issue_cache` already reads `ctx.snapshot.scope_rows`. This decision change should still be recorded on the issue so the docs and reviewers match the code.
pr_info/steps/step_2.md:82 — low — The acceptance criteria ask for "a test that context/All rows get a PR cell". Step 2 tests only that the source emits a `PR` fact for context and other-selector rows. No step checks that a context row ends up with a `PR_CELL` (contributor or publish path) or that All-view rows are assessed.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (~line 48), change branch-only cells to call `health_notes(health, since=None)` instead of reading `RowMemory.pr_unchanged_since`, so a closed PR's old 'unchanged since' time is never shown (matching summary.md §3: only cells with an open PR show the age line). Add a test to the step's test list: a branch-only cell whose RowMemory still holds a `pr_unchanged_since` value from an earlier PR shows no age line.
- In pr_info/steps/step_1.md (~line 36), remove the plan to keep `RECHECK`, `GRACE`, `UNKNOWN_RECHECK`, `UNKNOWN_RETRIES` and `is_final` as backward-compatibility re-exports in `pr_health.__all__`. Instead, use `move_symbol` so all callers import them from `pr_health_rules`. `pr_health.py` imports only the names it uses itself, and its `__all__` drops the moved names. Update the step's file list and checks to match.
- In the relevant step file (step_2.md or a later step that wires the contributor/publish path), add a test that a context row and an All-view (other-selector) row each end up with an assessed `PR_CELL`, not only that the source emits a `PR` fact for them. This covers the acceptance criterion 'context/All rows get a PR cell'.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

pr_info/steps/step_2.md:53 — low — The docstring list leaves out `PollContext` in `src/mcp_coder/hub/core/sources/base.py:17`. It says "expensive sources cover only ``active_keys``", which stops being true once `pr_health` reads `displayed_issue_keys(ctx.snapshot)`. Add that docstring to the step's docstring edits.
pr_info/steps/step_8.md:56 — low — The target check `cell.number is not None and cell.url` uses the remembered PR number of a merged-label row. On such a row, `PrCellContributor`'s branch-only path sets `number = remembered` when there is no open PR and branch CI fails. "Open CI run" would then open the merged PR's `/checks` instead of `ci_run_url`. Key the `/checks` target on an open PR (for example `cell.head_sha is not None` or a health-backed PR number), and add a test.

**Decisions**:

tasks

- In pr_info/steps/step_8.md (~line 56), make the target check use '/checks' only when the row has an open PR. Base it on `cell.head_sha is not None` or a health-backed PR number, not on `cell.number is not None and cell.url`. On a merged-label row, the branch-only path sets a remembered PR number; there, 'Open CI run' must fall back to `ci_run_url`. Add a test to the step: a branch-only cell with a remembered merged-PR number and failing branch CI targets `ci_run_url`, not the merged PR's /checks.
- In pr_info/steps/step_2.md (~line 53), add the `PollContext` docstring in `src/mcp_coder/hub/core/sources/base.py` to the step's docstring edits. It currently says 'expensive sources cover only ``active_keys``'. Note that `pr_health` covers `displayed_issue_keys(ctx.snapshot)` instead.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-13

**Findings**:

Round 3 review: no critical or high findings. One low inconsistency in step 8:

pr_info/steps/step_8.md:73 — low — The applies-test case "PR cell with number + `CI failing` → true" does not set `head_sha` or `ci_run_url`. Under the ALGORITHM at line 56, such a cell has no target, so `applies` returns false. The test case should say the cell has `head_sha`, as the run test at line 77 already does.

**Decisions**:

dismiss

**Changes**:

dismiss
