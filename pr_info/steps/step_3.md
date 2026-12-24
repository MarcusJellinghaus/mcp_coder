# Step 3 — Checklist order: toolkit before `init`

Issue point 3. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`). Implement
> step 3 only: move the toolkit step before `mcp-coder init` in both checklists. Run the
> project's checks, then make one commit.

## WHERE

- `docs/repository-setup/README.md` — "Quick Setup Checklist"
- `README.md` (root) — "Set up a repository (once)", numbered list

## WHAT

- Setup `README.md`: move "Configure a toolkit in `[tool.mcp-coder.toolkit]`" directly
  before the "Deploy Claude skills and agents with `mcp-coder init`" item. Add the reason in
  a few words: `init` deploys `.claude/knowledge_base/python.md` only when the
  `mcp-tools-py` toolkit is already configured.
- Root `README.md`: move item 5 ("Configure a toolkit…") before item 3 ("Deploy the Claude
  skills… `mcp-coder init`") and renumber; same short reason.

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): configure the toolkit before init`
