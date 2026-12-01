# review-plan review log 1

## Round 1 — 2026-12-01

**Findings**:

pr_info/steps/step_1.md:62 — medium — The verification regex includes `deptry_check` with no `\.(sh|bat)` suffix, so it also matches `run_deptry_check`. That name stays in `.claude/CLAUDE.md`, `.claude/settings.local.json`, `.claude/agents/*.md`, `docs/repository-setup/quality-and-security-checks.md:18,36` and `tool-inventory.md:57`. The "remaining hits only in …" list on lines 63–65 is therefore wrong, and the implementer may chase or edit files that are out of scope. Anchor it as `deptry_check\.(sh|bat)`.
pr_info/steps/step_11.md:67 — medium — Same unanchored `deptry_check` in the verification regex. It matches `run_deptry_check` in `quality-and-security-checks.md`, in `tool-inventory.md:57` and in step 11's own new `python.md` table row. The expected result "only the rewritten tool-inventory.md row remains" can never be met. Anchor it as `deptry_check\.(sh|bat)`.
pr_info/steps/step_7.md:1 — low — Steps 6, 7 and 8 are each a few comment or one-line edits to `.bat`/`.sh` files with no tests. Per planning_principles ("merge tiny steps"), they could be one step: "small shared-script fixes (lychee, test_profiler, repo-neutral headers)".

**Decisions**:

tasks

- In pr_info/steps/step_1.md:62, change the unanchored `deptry_check` alternative in the verification regex to `deptry_check\.(sh|bat)` so it stops matching `run_deptry_check`. Then check that the 'remaining hits only in …' list on lines 63–65 matches what the anchored regex actually finds.
- In pr_info/steps/step_11.md:67, change the unanchored `deptry_check` alternative in the verification regex to `deptry_check\.(sh|bat)` so it stops matching `run_deptry_check`. That match currently hits quality-and-security-checks.md, tool-inventory.md:57 and the new python.md row. Then make the expected result ('only the rewritten tool-inventory.md row remains') match what the anchored regex returns.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-01

**Findings**:

`pr_info/steps/step_1.md:54` — low — The "old row" quoted for `tool-inventory.md` does not match the file. The real line 112 has backticks around every name, and its MCP-replacement column lists `run_lint_imports_check`, `run_tach_check`, `run_vulture_check` in full instead of `run_lint_imports_check, ...`. An `edit_file` call that copies this text will fail to match. Quote the exact current line.

**Decisions**:

dismiss

**Changes**:

dismiss
