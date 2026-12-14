# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

pr_info/steps/step_1.md:106 — high — `delegate.py` site: the rebinding `part = metrics.elidedText(...)` sits under `if elide:`, but the generic ALGORITHM (step_1.md:96-99) says to rename the loop variable to `raw_part` and keep using `part`. Followed as written, `part` is unbound for the prefix and link parts, so the paint path raises UnboundLocalError. mypy won't flag it, and `tests/hub/ui/test_delegate.py` is `hub_ui_integration`, which the unit filter and the gate exclude. Fix: spell out the edit, e.g. `for raw_part, font, pen, elide in …:` with the guard on `raw_part`, then `part = metrics.elidedText(raw_part, …) if elide else raw_part`, and drop the "check the loop header first" hedge.

pr_info/steps/step_1.md:43 — low — The new `select` comment says why `PL` as a whole stays off, but not why `PLE`/`PLW` are now on (ruff takes over pylint's E/W ground because pylint only runs in CI, #1860). The repo principle "every enabled or rejected choice has a recorded reason" (quality-and-security-checks.md:28) wants that reason in the comment, so add the issue number.

pr_info/steps/step_1.md:131 — low — "Done when" checks ruff with the gate's ruff (mcp-tools-py env, `ruff>=0.16.8`). CI uses `ruff~=0.17.2`, and the issue's constraints say newly stable PLE/PLW rules can make the two disagree. The step has no instruction to check against the CI ruff version, or to record a mismatch when the precondition reports a different hit set.

**Decisions**:

tasks

- In pr_info/steps/step_1.md around line 106 (delegate.py site), spell out the exact edit so `part` is always bound: change the loop header to `for raw_part, font, pen, elide in ...:`, apply the existing guard to `raw_part`, then set `part = metrics.elidedText(raw_part, ...) if elide else raw_part`. Make the generic ALGORITHM at lines 96-99 match this, and remove the 'check the loop header first' hedge.
- In pr_info/steps/step_1.md around line 43, extend the planned `select` comment so it also says why PLE/PLW are enabled: ruff takes over pylint's E/W checks because pylint only runs in CI. Cite #1860.
- In the 'Done when' section of pr_info/steps/step_1.md around line 131, add an instruction to check the PLE/PLW hit set against the CI ruff version (`ruff~=0.17.2`) as well as the gate's ruff. If the two report different hits, record the mismatch in the step.

**Changes**:

applied
applied
applied
applied
