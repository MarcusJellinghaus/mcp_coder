# Step 12 — Rebase interpreter

Issue point 13. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_12.md`). Implement
> step 12 only: correct the sentence in `repo.md` about the interpreter the automated
> rebase runs pytest with. Run the project's checks, then make one commit.

## WHERE

`docs/repository-setup/repo.md` — the sentence "The automated LLM rebase runs pytest in the
mcp-coder tool environment (`sys.executable`)…" at the end of "`.gitignore` Entries".

## WHAT

Replace with: the automated LLM rebase runs pytest with the interpreter of `VIRTUAL_ENV`
when it is set, else with the mcp-coder tool environment (`sys.executable`); the repo's
test dependencies must be installed in that environment.

Source of truth: `_build_context` in `mcp_tools_py/toolkit.py` (read with
`get_library_source`) — VIRTUAL_ENV first, `sys.executable` otherwise.

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): correct the rebase interpreter`
