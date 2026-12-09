# Summary — #1676: Move the implement-step test rules from CLAUDE.md into the implementation prompt

## Goal

`.claude/CLAUDE.md` is read by every session (interactive, icoder, all workflows), but its
**Pytest:** paragraph contains a rule that only applies to implement steps ("in an implement
step, before completing the step, with its "Quality checks" sub-task" and "Misses are caught
later: …"). That rule moves into the implement workflow's own prompt. CLAUDE.md keeps only the
generic rule ("Run the full unit suite once, before you finish").

## Architectural / design changes

No code or architecture change — this is a relocation of an instruction:

- **Before:** the implement-step rule lives in the repo-level CLAUDE.md, so every session in this
  repo sees it. Implement runs in *other* repos never see it, because `prompts.md` ships with
  mcp-coder but CLAUDE.md does not.
- **After:** the shipped implementation prompt (`src/mcp_coder/prompts/prompts.md`, §2 "FOR EACH
  SUB-TASK") carries the rule, so it applies to the implement runs of every repo and no other
  session. CLAUDE.md holds only the session-neutral rule.
- The new bullet stays language-neutral (no tool names), because `prompts.md` drives non-Python
  projects too. Its "changed modules" half is conditional ("where the project's checks can select
  them"), because the command toolkit re-runs checks with exact argv only.
- A test pins the new bullet. It uses the same substring pattern as `_CI_FIX_CHECK_SCOPE`.

## Files modified

| File | Change |
|------|--------|
| `.claude/CLAUDE.md` | Pytest paragraph: drop the implement-step clause and the "Misses are caught later" sentence |
| `src/mcp_coder/prompts/prompts.md` | New §2 bullet in "Implementation Prompt Template using task tracker" |
| `tests/prompts/test_workflow_prompt_text.py` | New constant `_IMPLEMENT_FULL_SUITE_ONCE` + one test |
| `docs/processes-prompts/processes/05-implementation.md` | One bullet reworded |

No files or folders are created (besides these plan files). No Python source module changes.

## Explicitly unchanged

- The `[check_instructions]` fragment (mcp-tools-py), mcp-workspace, the Task Tracker Update
  prompt, the planning prompts, the Finalisation prompt, the CI Fix prompt, `system-prompt.md`,
  and the "Quality gates" sentence in `docs/architecture/architecture.md`.
- In CLAUDE.md: the unit-filter sentence (incl. "as the `implement_final` gate's `test@quick`
  does"), the integration-marker paragraph, the recipes, the markers and the Pylint line.

## Steps

One step: the CLAUDE.md removal and the prompt addition are two halves of one move and are not
independent — doing only one would lose or duplicate the rule.

- [Step 1](step_1.md) — pin the new bullet in a test, add it to the prompt, trim CLAUDE.md,
  update the process doc.
