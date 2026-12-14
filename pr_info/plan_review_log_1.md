# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_4.md:37` — medium — Step 4 only changes `docs/repository-setup/claude-code.md` line 29. In that file, line 84 lists `/epic_run` with the skills `init` deploys, and line 88 says everything listed below it ("Deployed automatically by `mcp-coder init`") is deployed, including `epic-run-operator.md` (line 100). Both statements become wrong because `init` will no longer deploy these mcp-coder-only files (Decision 8). Add a "not deployed by `init`" note to both entries.
`pr_info/steps/step_3.md:40` — low — The reworded `_GENERIC_REMINDER` line ("Without --update, files that already existed were kept…") is also printed after `--update` and `--dry-run` runs, because the step 3 algorithm (line 57) logs the reminder in both modes. In update mode that line contradicts what the command just did. Either print this line only in default mode, or word it so it holds in both modes.

**Decisions**:

tasks

- In pr_info/steps/step_4.md, extend the docs change to docs/repository-setup/claude-code.md: besides line 29, add a 'not deployed by `init`' note to the `/epic_run` entry (around line 84) and to the `epic-run-operator.md` entry (around line 100), or otherwise qualify the 'Deployed automatically by `mcp-coder init`' statement (around line 88), so the doc agrees with Decision 8.
- In pr_info/steps/step_3.md, fix the reworded `_GENERIC_REMINDER` line ('Without --update, files that already existed were kept…') so it is correct after `--update` and `--dry-run` runs too: print that line only in default mode (update the algorithm around line 57), or reword it so it holds in every mode.

**Changes**:

applied
applied
applied
