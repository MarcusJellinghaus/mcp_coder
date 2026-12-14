# Step 2 — Document the C901 gate

## LLM prompt

> Read `pr_info/steps/summary.md` and this file. Implement Step 2 only: name ruff `C901`
> in `docs/repository-setup/quality-and-security-checks.md` (Overview Lint row and Lint
> section) and add one generic Conventions line to `.claude/knowledge_base/python.md`.
> Documentation only — no code or config changes. One commit.

## WHERE

- `docs/repository-setup/quality-and-security-checks.md`
  - Overview table, row `[Lint](#lint)`.
  - Section `## Lint` (the paragraph listing the rule groups).
- `.claude/knowledge_base/python.md`, section `## Conventions`, directly after the
  `**Function-local imports need a reason**` bullet.

## WHAT

1. Overview Lint row:
   - tool column `ruff` → `ruff, \`C901\``
   - references column: append `, #1883` after `#1175`.
2. Lint section: after the `PLC0415` clause, add
   `` `C901` (McCabe complexity, limit 15, chosen over radon / xenon in #1844; existing
   hits carry `# noqa: C901  # complexity baseline, <issue>` naming the issue that
   removes it, #1883) ``, keeping the sentence's `and \`I\` (#1175)` ending.
3. `python.md` bullet (generic — no mcp-coder paths, no issue numbers; the file is
   deployed to other repos by `mcp-coder init`):
   ```markdown
   - **Complexity limit** (repos selecting ruff `C901`): split a function that exceeds the limit; never add a `# noqa: C901`. Only an existing baseline carries them, each naming the issue that removes it.
   ```

## HOW

Plain Markdown edits; keep the surrounding line wrapping of the Lint paragraph.

## ALGORITHM

None (text edits only).

## DATA

None.

## Commit

`docs: document ruff C901 complexity gate`
