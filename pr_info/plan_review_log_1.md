# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

`pr_info/steps/step_1.md:72` — low — The algorithm passes `issue["blocked_by_open"]` straight to `_waiting(count: int)`. That field is typed `int | None` and `has_open_blocker` does not narrow it, so mypy will report arg-type. Use `issue.get("blocked_by_open") or 0`.
`pr_info/steps/step_1.md:134` — low — The "both" case expects a `"held: wait"` why-line, but with the fixture catalogue (`wait` has description "Waiting") `HoldContributor` emits `"held: wait — Waiting"`. Assert a prefix or that exact text, not equality with `"held: wait"`.
`pr_info/steps/step_1.md:145` — low — No table case covers a released row with a closed cross-repo ref (expected `"blocker owner/other#5 closed — re-analysis"`). The acceptance criterion names release by a blocker in another configured repo, and the `_ref_text` path in `_released` is only tested for the held case.

**Decisions**:

tasks

- In pr_info/steps/step_1.md around line 72, change the algorithm so it passes `issue.get("blocked_by_open") or 0` to `_waiting(count: int)` instead of `issue["blocked_by_open"]`. The field is typed `int | None` and `has_open_blocker` does not narrow it, so the current version fails mypy with arg-type.
- In pr_info/steps/step_1.md around line 134, fix the expected why-line in the "both" test case. With the fixture catalogue (`wait` has description "Waiting"), HoldContributor emits `"held: wait — Waiting"`, so assert that exact text instead of `"held: wait"`.
- In pr_info/steps/step_1.md near line 145, add a table test case for a released row whose blocker is a closed cross-repo ref. It should expect the why-line `"blocker owner/other#5 closed — re-analysis"`, so the `_ref_text` path in `_released` is tested for the release-by-another-repo acceptance criterion.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
