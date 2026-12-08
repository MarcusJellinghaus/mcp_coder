# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

`pr_info/steps/step_1.md:40` — medium — `_COMMENT` removes text from any `<!--` to the end of the body when there is no closing `-->`. It runs before fence and inline-code handling, so a literal `<!--` with no later `-->` (in inline code, a fenced HTML example, or mid-line text) silently drops every task after it. GitHub treats an unclosed `<!--` as a comment only when it starts a line, and shows it as plain text mid-line. Fix: always remove closed `<!--…-->`, but run to end-of-body only when the unclosed `<!--` starts a line. Add a table case such as ``- [ ] handle `<!--` `` followed by `- [ ] b`, expecting total 2.
`pr_info/steps/step_1.md:44` — low — The docstring's accepted edge cases say "`<!--` inside a code fence is treated as a comment" but not the result: with no later `-->`, every task after that point is lost. State it, or remove the risk with the medium fix above.
`pr_info/steps/step_2.md:75` — low — The plan does not say that every memo test, not only the scale check (line 88), must use its own `TasksContributor()`. The registered `CONTRIBUTORS[...]` instance is a module-level singleton whose memo persists across tests in the same xdist worker, so call counts would depend on test order.
`pr_info/steps/summary.md:83` — low — `docs/hub/data-inventory/row-view.md:31` (`cells` row) still lists "missing: F2, F3, T1" after T1 ships. Add it to step 5's doc fixes (T1 only).
`pr_info/steps/summary.md:96` — low — Step 5 only edits two doc rows, which is too small for its own commit under planning_principles ("Merge tiny … steps"). Merge it into step 4, as the issue's proposed step 3 does (UI test + doc fixes).

**Decisions**:

tasks

- In pr_info/steps/step_1.md (~line 40), change the `_COMMENT` handling: always remove closed `<!--…-->` comments, but only remove to end-of-body when the unclosed `<!--` starts a line (matching GitHub rendering). A mid-line or inline-code `<!--` with no closing `-->` must not drop later tasks. Add a table test case: "- [ ] handle `<!--`" followed by "- [ ] b", expecting total 2. Update the docstring's accepted edge cases (~line 44) to match the new behaviour.
- In pr_info/steps/step_2.md (~line 75), state that every memo test must create its own `TasksContributor()` instance, not use the registered `CONTRIBUTORS[...]` singleton. Its memo persists across tests in an xdist worker, so call counts would depend on test order.
- In pr_info/steps/summary.md, add `docs/hub/data-inventory/row-view.md:31` (`cells` row) to the doc fixes. Remove only T1 from its "missing: F2, F3, T1" list.
- In pr_info/steps/summary.md (~line 96) and the step files, merge step 5 (doc fixes) into step 4 (UI test + doc fixes) as the issue proposes. Delete the separate step_5.md and renumber the steps and references to match.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`pr_info/steps/step_1.md:45` — medium — `_FENCE` opens a fence on any line that starts with three or more backticks (lines 61–63), even when backticks follow on the same line. A line-start inline code span such as ``` ```mcp-coder verify``` ``` is not a fence: CommonMark does not allow backticks in a backtick fence's info string, so GitHub renders it as inline code. The fence never closes, so every task after that line is silently dropped. Fix: open a backtick fence only when the rest of the line has no backtick. Add a table case: ``` ```x``` ``` followed by `- [ ] a`, expecting total 1.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (~line 45, and the fence rules at lines 61-63), open a backtick fence only when the rest of the line after the opening backticks contains no backtick character. Per CommonMark, a line made of three backticks, x, then three backticks is inline code, not a fence. Add a table test case: that line followed by '- [ ] a', expecting total 1.

**Changes**:

applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
