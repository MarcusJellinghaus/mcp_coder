# review-plan review log 1

## Round 1 — 2026-12-12

**Findings**:

pr_info/steps/step_5.md:11 — low — Step 5 changes `_status_sort` but updates no docs. `docs/hub/data-model.md:248` still says the Status sort is "by `flow`, then prefix", which no longer mentions the work-order position as the last key. Add a Docs line for it.
pr_info/steps/step_2.md:11 — low — Step 2 adds two new why-lines ("M transitively · in a dependency cycle · on critical path" and "merge first: unblocks N"). It has no Docs section, so the §4.10 `why` text in `docs/hub/data-model.md:373` ("`why` adds hold, PR, mismatch, launch-outcome lines") will not mention them.
pr_info/steps/step_6.md:61 — low — The list of test helpers that inject `capacity_reader=lambda: None` misses `tests/hub/core/sources/test_jenkins.py:385` (`test_clock_time_on_facts`). That test builds `JenkinsSource(...)` directly and calls `poll()`, so it still reads the developer's `config.toml`. Inject the reader there too.

**Decisions**:

tasks

- In pr_info/steps/step_5.md, add a Docs entry: update docs/hub/data-model.md (around line 248) so the Status sort description names the work-order position as the final sort key after `flow` and prefix.
- In pr_info/steps/step_2.md, add a Docs section: update the §4.10 `why` description in docs/hub/data-model.md (around line 373) to list the new why-lines (transitive blocks count / dependency cycle / critical path, and 'merge first: unblocks N').
- In pr_info/steps/step_6.md (around line 61), add tests/hub/core/sources/test_jenkins.py `test_clock_time_on_facts` (~line 385) to the tests that inject `capacity_reader=lambda: None` into `JenkinsSource(...)`, so it does not read the developer's config.toml.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-12

**Findings**:

pr_info/steps/step_4.md:43 — low — The tooltip appends `· {blocks_count} transitively` whenever the row has dependents in the node set. A 2-cycle row (one direct dependent, `blocks_count` 0) therefore shows "blocks #3 · 0 transitively". The issue says cycle rows should mention the cycle instead of "0 transitively", and step 2 already does that for the why-line. Add the transitive part only when `blocks_count > 0` (or when the row is not `in_cycle`), and add that case to the tooltip tests.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 43), change the tooltip rule so `· {blocks_count} transitively` is appended only when `blocks_count > 0`. A cycle row with `blocks_count` 0 must show the cycle text instead of '0 transitively', matching step 2's why-line. Add a tooltip test for a 2-cycle row (one direct dependent, blocks_count 0) that asserts '0 transitively' is not shown.

**Changes**:

applied
applied

## Round 3 — 2026-12-12

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
