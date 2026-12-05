# review-plan review log 1

## Round 1 — 2026-12-05

**Findings**:

`pr_info/steps/step_1.md:8` — low — The step's check list (format, pylint, mypy, fast pytest) leaves out lint-imports and tach, which the issue's acceptance criteria require. CI also runs `vulture src tests`, which could flag `IgnoreLabel` fields that only test equality uses. Add lint-imports, tach and vulture to the step's exit checks.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 8), add lint-imports (mcp__mcp-tools-py__run_lint_imports_check), tach (mcp__mcp-tools-py__run_tach_check) and vulture (mcp__mcp-tools-py__run_vulture_check) to the step's exit checks, next to format, pylint, mypy and fast pytest. These checks belong there because the issue's acceptance criteria require lint-imports and tach, and CI runs vulture on src and tests.

**Changes**:

applied
applied

## Round 2 — 2026-12-05

**Findings**:

`pr_info/steps/step_1.md:90` — medium — The frozen test assigns to `spec.name`. mypy checks tests and rejects writes to a frozen dataclass field ("Property "name" defined in "IgnoreLabel" is read-only" [misc]). Step 1 requires mypy to pass, so the step should say how to write that line, e.g. `setattr(spec, "name", "x")` or `spec.name = "x"  # type: ignore[misc]`. (I did not run mypy on this; it is a known behaviour of mypy's dataclass plugin.)
`pr_info/steps/step_2.md:20` — low — The issue's acceptance criteria say the docs must describe `Overview` as still accepted. The replacement texts for `docs/cli-reference.md`, `docs/repository-setup/github.md` and `tools/jenkins_status_check.md` (lines 20–23) only add `Epic` to the list. Only `label-setup.md` says `Overview` is still accepted, even though the prompt at line 6 asks for that wording everywhere.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 90), say how the frozen-dataclass test should write the attribute so mypy passes. Use `setattr(spec, "name", "x")` inside `pytest.raises(dataclasses.FrozenInstanceError)`, or `spec.name = "x"  # type: ignore[misc]`. Without this, mypy's read-only-property error breaks the mypy check that step 1 requires.
- In pr_info/steps/step_2.md (lines 20-23), add wording that `Overview` is still accepted to the replacement texts for docs/cli-reference.md, docs/repository-setup/github.md and tools/jenkins_status_check.md. Today only label-setup.md says this, but the issue's acceptance criteria and the prompt at line 6 ask for it everywhere.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-05

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
